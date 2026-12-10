"""Exercise real HA coordinators/entities; skipped outside a HA Python environment."""

import asyncio
from datetime import timedelta
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import MappingProxyType
import unittest
from unittest.mock import AsyncMock, Mock, patch

from requests.exceptions import HTTPError, Timeout

from test_oilprice import NEXT_TIME, vertical_html

ROOT = Path(__file__).resolve().parents[1]
HAS_HA = importlib.util.find_spec("homeassistant") is not None
if HAS_HA:
    sys.path.insert(0, str(ROOT))
    from homeassistant.config_entries import ConfigEntries, ConfigEntry
    from homeassistant.core import HomeAssistant

    from custom_components import oilprice
    from custom_components.oilprice import coordinator as coordinator_module, sensor
    from custom_components.oilprice.api import region_url
    from custom_components.oilprice.const import UPDATE_INTERVAL, VERSION
    from custom_components.oilprice.coordinator import OilPriceDataUpdateCoordinator


@unittest.skipUnless(HAS_HA, "Run in the Home Assistant Python environment for lifecycle coverage")
class EntityTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # No TemporaryDirectory: test output remains recoverable, never auto-deleted.
        self.hass = HomeAssistant(tempfile.mkdtemp(prefix="oilprice-test-"))
        self.hass.config_entries = ConfigEntries(self.hass, {})
        self.coordinators = []

    async def asyncTearDown(self):
        for coordinator in self.coordinators:
            await coordinator.async_shutdown()
        await self.hass.async_stop(force=True)

    def entry(self, name="油价", region="zhejiang"):
        return ConfigEntry(
            version=1, minor_version=1, domain="oilprice", title=name,
            data={"name": name, "region": region}, options={}, source="user",
            unique_id=name, discovery_keys=MappingProxyType({}), subentries_data=[],
        )

    def coordinator(self, region="zhejiang", entry=None):
        coordinator = OilPriceDataUpdateCoordinator(self.hass, "油价", region, entry)
        self.coordinators.append(coordinator)
        return coordinator

    def response(self, values=None):
        response = Mock()
        response.content = (vertical_html(values) if values else vertical_html()).encode("utf-8")
        return response

    async def refresh(self, coordinator, response=None):
        with patch.object(coordinator_module, "request", return_value=response or self.response()) as request:
            await coordinator.async_refresh()
        return request

    async def test_request_contract_executor_and_overview_compatibility(self):
        coordinator = self.coordinator("shanxi-3")
        with patch.object(self.hass, "async_add_executor_job", wraps=self.hass.async_add_executor_job) as executor:
            request = await self.refresh(coordinator)
        executor.assert_called_once()
        request.assert_called_once()
        self.assertEqual(request.call_args.args, ("GET", region_url("shanxi-3")))
        self.assertEqual(request.call_args.kwargs["timeout"], 10)
        self.assertEqual(coordinator.update_interval, timedelta(hours=8))
        overview = sensor.OilPriceSensor(coordinator, "最新油价")
        self.assertEqual(overview.name, "最新油价")
        self.assertIsNone(overview.unique_id)
        self.assertIsNone(overview.device_info)
        self.assertFalse(overview.has_entity_name)
        self.assertFalse(overview.should_poll)
        self.assertEqual(overview.native_value, NEXT_TIME)
        self.assertEqual(set(overview.extra_state_attributes), {"92", "95", "98", "0", "tips", "tips_full", "source", "source_url", "update_time", "status"})
        self.assertEqual(overview.extra_state_attributes["status"], "online")

    async def test_numeric_metadata_and_shared_snapshot(self):
        entry = self.entry()
        coordinator = self.coordinator(entry=entry)
        await self.refresh(coordinator)
        entities = sensor._entities(coordinator, "油价", "zhejiang", entry)
        self.assertEqual(len(entities), 5)
        self.assertEqual(len({id(e.coordinator) for e in entities}), 1)
        for entity, expected in zip(entities[1:], (7.11, 7.22, 7.33, 7.44)):
            self.assertFalse(entity.has_entity_name)
            self.assertIsInstance(entity.native_value, float)
            self.assertEqual(entity.native_value, expected)
            self.assertEqual(entity.native_unit_of_measurement, "元/升")
            self.assertEqual(entity.state_class, "measurement")
            self.assertEqual(entity.suggested_display_precision, 2)
            self.assertIsNone(entity.device_class)
            self.assertTrue(entity.entity_registry_enabled_default)
            self.assertIsNone(entity.extra_state_attributes)
            self.assertEqual(entity.device_info.identifiers, {("oilprice", entry.entry_id)})
            self.assertEqual(entity.device_info.name, "油价")

    async def test_missing_grade_and_atomic_replacement(self):
        coordinator = self.coordinator()
        await self.refresh(coordinator)
        entities = sensor._entities(coordinator, "油价", "zhejiang")
        old = coordinator.data
        await self.refresh(coordinator, self.response(("8.11", "8.22", "-", "8.44")))
        self.assertTrue(all(e.available for e in entities))
        self.assertIsNone(entities[3].native_value)
        self.assertIsNone(entities[0].extra_state_attributes["98"])
        self.assertEqual(entities[1].native_value, 8.11)
        self.assertEqual(old["98"], "7.33")

    async def test_failures_preserve_snapshot_and_recovery_clears_errors(self):
        coordinator = self.coordinator()
        await self.refresh(coordinator)
        entities = sensor._entities(coordinator, "油价", "zhejiang")
        for failure in (Timeout("timeout"), HTTPError("503 unavailable"), ValueError("invalid page")):
            with self.subTest(failure=failure):
                with patch.object(coordinator, "_fetch_data", side_effect=failure), self.assertLogs(coordinator_module._LOGGER, level="ERROR"):
                    await coordinator.async_refresh()
                self.assertTrue(all(not e.available for e in entities))
                self.assertEqual(entities[0].native_value, "Unavailable")
                self.assertEqual(entities[0].extra_state_attributes["92"], "7.11")
                self.assertEqual(entities[0].extra_state_attributes["status"], "offline")
                self.assertIn("error", entities[0].extra_state_attributes)
                await self.refresh(coordinator)
                self.assertTrue(all(e.available for e in entities))
                self.assertNotIn("error", entities[0].extra_state_attributes)

    async def test_initial_failure_still_loads_five_entities(self):
        for yaml in (False, True):
            with self.subTest(yaml=yaml):
                added = Mock()
                entry = self.entry()
                with patch.object(coordinator_module, "request", side_effect=Timeout("offline")), self.assertLogs(coordinator_module._LOGGER, level="ERROR"):
                    if yaml:
                        await sensor.async_setup_platform(self.hass, entry.data, added)
                    else:
                        async def forward(hass_entry, platforms):
                            await sensor.async_setup_entry(self.hass, hass_entry, added)
                        with patch.object(self.hass.config_entries, "async_forward_entry_setups", side_effect=forward):
                            self.assertTrue(await oilprice.async_setup_entry(self.hass, entry))
                entities = added.call_args.args[0]
                self.coordinators.append(entities[0].coordinator)
                self.assertEqual(len(entities), 5)
                self.assertEqual(len(added.call_args.args), 1)  # No update_before_add requests.
                self.assertTrue(all(not e.available for e in entities))
                self.assertEqual(entities[0].extra_state_attributes["status"], "offline")

    async def test_setup_paths_fetch_once_and_identity_is_stable(self):
        entry = self.entry()
        results = []
        for yaml in (False, True):
            added = Mock()
            with patch.object(coordinator_module, "request", return_value=self.response()) as request:
                if yaml:
                    config = {"platform": "oilprice", **entry.data}
                    sensor.PLATFORM_SCHEMA(config)
                    await sensor.async_setup_platform(self.hass, config, added)
                else:
                    async def forward(hass_entry, platforms):
                        await sensor.async_setup_entry(self.hass, hass_entry, added)
                    with patch.object(self.hass.config_entries, "async_forward_entry_setups", side_effect=forward):
                        await oilprice.async_setup_entry(self.hass, entry)
            request.assert_called_once()
            entities = added.call_args.args[0]
            self.coordinators.append(entities[0].coordinator)
            self.assertEqual(len(entities), 5)
            results.append(entities)
        ids = [e.unique_id for group in results for e in group[1:]]
        self.assertEqual(len(ids), len(set(ids)))
        recreated = sensor._entities(results[0][0].coordinator, "改名", "zhejiang", entry)
        self.assertEqual([e.unique_id for e in results[0][1:]], [e.unique_id for e in recreated[1:]])
        alias_a = sensor._entities(results[1][0].coordinator, "陕西", "shanxi-3")
        alias_b = sensor._entities(results[1][0].coordinator, "陕西", "shanxisheng")
        self.assertEqual([e.unique_id for e in alias_a], [e.unique_id for e in alias_b])
        self.assertTrue(all(e.device_info is None for e in results[1]))
        second_entry = self.entry("另一个配置")
        second = sensor._entities(results[0][0].coordinator, "油价", "zhejiang", second_entry)
        self.assertTrue(set(ids).isdisjoint(e.unique_id for e in second[1:]))

    async def test_five_concurrent_manual_updates_coalesce(self):
        coordinator = self.coordinator()
        await self.refresh(coordinator)
        entities = sensor._entities(coordinator, "油价", "zhejiang")
        with patch.object(coordinator_module, "request", return_value=self.response()) as request:
            await asyncio.gather(*(entity.async_update() for entity in entities))
            await asyncio.sleep(1.15)
            await self.hass.async_block_till_done()
        request.assert_called_once()

    async def test_remove_listeners_stops_polling(self):
        coordinator = self.coordinator()
        coordinator.update_interval = timedelta(seconds=0.05)
        await self.refresh(coordinator)
        updated = asyncio.Event()
        listeners = [updated.set for _ in range(5)]
        remove = [coordinator.async_add_listener(listener) for listener in listeners]
        with patch.object(coordinator_module, "request", return_value=self.response()) as request:
            # HA staggers scheduled polls; wait for completion rather than
            # depending on a particular random timer offset.
            await asyncio.wait_for(updated.wait(), timeout=2)
            await self.hass.async_block_till_done()
            for unsubscribe in remove:
                unsubscribe()
            count = request.call_count
            self.assertGreater(count, 0)
            await asyncio.sleep(0.15)
            await self.hass.async_block_till_done()
            self.assertEqual(request.call_count, count)

    async def test_unload_stops_queued_refresh_and_reload_uses_ha_lifecycle(self):
        entry = self.entry()
        entry.runtime_data = coordinator = self.coordinator(entry=entry)
        await self.refresh(coordinator)
        with patch.object(coordinator_module, "request", return_value=self.response()) as request:
            await coordinator.async_request_refresh()
            with patch.object(self.hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=True)):
                self.assertTrue(await oilprice.async_unload_entry(self.hass, entry))
            self.assertIsNone(entry.runtime_data)
            await asyncio.sleep(1.15)
            request.assert_not_called()
        with patch.object(self.hass.config_entries, "async_reload", new=AsyncMock(return_value=True)) as reload:
            self.assertTrue(await oilprice.async_reload_entry(self.hass, entry))
            reload.assert_awaited_once_with(entry.entry_id)

    async def test_unsuccessful_unload_keeps_coordinator(self):
        entry = self.entry()
        entry.runtime_data = coordinator = self.coordinator(entry=entry)
        with patch.object(self.hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=False)):
            self.assertFalse(await oilprice.async_unload_entry(self.hass, entry))
        self.assertIs(entry.runtime_data, coordinator)
        await self.refresh(coordinator)
        self.assertTrue(coordinator.last_update_success)

    async def test_failed_forwarding_shuts_down_coordinator(self):
        entry = self.entry()
        with patch.object(coordinator_module, "request", return_value=self.response()), patch.object(self.hass.config_entries, "async_forward_entry_setups", side_effect=RuntimeError("setup failure")):
            with self.assertRaisesRegex(RuntimeError, "setup failure"):
                await oilprice.async_setup_entry(self.hass, entry)
        self.coordinators.append(entry.runtime_data)
        with patch.object(coordinator_module, "request") as request:
            await entry.runtime_data.async_refresh()
            request.assert_not_called()

    async def test_versions_and_config_flow_remain_compatible(self):
        manifest = json.loads((ROOT / "custom_components/oilprice/manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], VERSION)
        self.assertEqual(sensor.__version__, "1.2.0")
        self.assertEqual(UPDATE_INTERVAL, timedelta(hours=8))
        from custom_components.oilprice.config_flow import OilPriceConfigFlow
        self.assertEqual(OilPriceConfigFlow.VERSION, 1)
        self.assertNotIn("CONNECTION_CLASS", OilPriceConfigFlow.__dict__)

    async def test_yaml_source_and_full_mode_fetch_once(self):
        from test_sources import OLD_TIPS, old_html
        config = sensor.PLATFORM_SCHEMA({"platform": "oilprice", "name": "油价", "region": "shanxisheng", "source": "qiyoujiage", "tips_mode": "full"})
        response = Mock(content=old_html().encode("utf-8"))
        added = Mock()
        with patch.object(coordinator_module, "request", return_value=response) as request:
            await sensor.async_setup_platform(self.hass, config, added)
        entities = added.call_args.args[0]
        self.coordinators.append(entities[0].coordinator)
        request.assert_called_once()
        self.assertEqual(request.call_args.args[1], "http://www.qiyoujiage.com/shanxi-3.shtml")
        self.assertEqual(len(entities), 5)
        self.assertEqual(entities[0].extra_state_attributes["tips"], OLD_TIPS)
        self.assertEqual(entities[0].extra_state_attributes["source"], "qiyoujiage")

    async def test_entry_options_override_original_source_and_reload_listener(self):
        from test_sources import old_html
        entry = ConfigEntry(
            version=1, minor_version=1, domain="oilprice", title="油价",
            data={"name": "油价", "region": "zhejiang", "source": "huangjinjiage", "tips_mode": "full"},
            options={"source": "qiyoujiage", "tips_mode": "concise"}, source="user",
            unique_id="油价", discovery_keys=MappingProxyType({}), subentries_data=[],
        )
        with patch.object(coordinator_module, "request", return_value=Mock(content=old_html().encode("utf-8"))), patch.object(self.hass.config_entries, "async_forward_entry_setups", new=AsyncMock()):
            await oilprice.async_setup_entry(self.hass, entry)
        self.coordinators.append(entry.runtime_data)
        self.assertEqual(entry.runtime_data.source, "qiyoujiage")
        self.assertEqual(entry.runtime_data.tips_mode, "concise")
        with patch.object(self.hass.config_entries, "async_reload", new=AsyncMock(return_value=True)) as reload:
            await oilprice.async_update_options(self.hass, entry)
            reload.assert_awaited_once_with(entry.entry_id)

    async def test_fresh_source_failure_never_reuses_previous_source_prices(self):
        current = self.coordinator()
        await self.refresh(current)
        changed = OilPriceDataUpdateCoordinator(self.hass, "油价", "zhejiang", source="qiyoujiage")
        self.coordinators.append(changed)
        with patch.object(coordinator_module, "request", side_effect=Timeout("selected source offline")), self.assertLogs(coordinator_module._LOGGER, level="ERROR"):
            await changed.async_refresh()
        entities = sensor._entities(changed, "油价", "zhejiang")
        self.assertTrue(all(not e.available for e in entities))
        self.assertNotIn("92", entities[0].extra_state_attributes)
        self.assertEqual(entities[0].extra_state_attributes["source"], "qiyoujiage")
        self.assertEqual(current.data["92"], "7.11")

    async def test_source_and_mode_do_not_change_entity_identity(self):
        entry = self.entry()
        original = sensor._entities(self.coordinator(), "油价", "zhejiang", entry)
        changed = OilPriceDataUpdateCoordinator(self.hass, "油价", "zhejiang", source="qiyoujiage", tips_mode="full")
        self.coordinators.append(changed)
        replacement = sensor._entities(changed, "油价", "zhejiang", entry)
        self.assertEqual([e.unique_id for e in original], [e.unique_id for e in replacement])
        self.assertEqual([e.name for e in original], [e.name for e in replacement])

    async def test_setup_form_selectors_and_legacy_input_defaults(self):
        from custom_components.oilprice.config_flow import OilPriceConfigFlow
        flow = OilPriceConfigFlow()
        flow.hass = self.hass
        form = await flow.async_step_user()
        fields = {key.schema for key in form["data_schema"].schema}
        self.assertEqual(fields, {"name", "region", "source", "tips_mode"})
        with patch.object(flow, "async_set_unique_id", new=AsyncMock()), patch.object(flow, "_abort_if_unique_id_configured"):
            result = await flow.async_step_user({"name": "油价", "region": "zhejiang"})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["source"], "huangjinjiage")
        self.assertEqual(result["data"]["tips_mode"], "concise")

    async def test_options_form_prefill_save_and_invalid_input(self):
        from custom_components.oilprice.config_flow import OilPriceOptionsFlow
        entry = self.entry()
        flow = OilPriceOptionsFlow()
        flow.hass = self.hass
        with patch.object(OilPriceOptionsFlow, "config_entry", new=property(lambda _: entry)):
            form = await flow.async_step_init()
            defaults = {key.schema: key.default() for key in form["data_schema"].schema}
            self.assertEqual(defaults, {"source": "huangjinjiage", "tips_mode": "concise"})
            saved = await flow.async_step_init({"source": "qiyoujiage", "tips_mode": "full"})
            self.assertEqual(saved["data"], {"source": "qiyoujiage", "tips_mode": "full"})
            invalid = await flow.async_step_init({"source": "other", "tips_mode": "full"})
            self.assertEqual(invalid["errors"], {"base": "invalid_settings"})

    async def test_translated_selector_keys_are_complete(self):
        root = ROOT / "custom_components/oilprice"
        def leaves(value, prefix=""):
            return {key for k, v in value.items() for key in (leaves(v, prefix + k + ".") if isinstance(v, dict) else {prefix + k})}
        english = json.loads((root / "strings.json").read_text(encoding="utf-8"))
        for language in ("en", "zh-Hans"):
            translation = json.loads((root / f"translations/{language}.json").read_text(encoding="utf-8"))
            self.assertEqual(leaves(translation), leaves(english))
            self.assertEqual(set(translation["selector"]["source"]["options"]), {"huangjinjiage", "qiyoujiage"})

    async def test_native_ha_translation_loader_without_server_credentials(self):
        from homeassistant import loader
        from homeassistant.helpers.translation import async_get_translations
        # Read the copied source bundle through HA's own loader in this isolated
        # process; never use the running service's auth or configuration storage.
        self.hass.config.config_dir = str(ROOT)
        loader.async_setup(self.hass)
        for language, source_label, site_label in (
            ("en", "Data source", "Huangjinjiage"),
            ("zh-Hans", "数据来源", "金价查询网"),
        ):
            resources = {}
            for category in ("config", "options", "selector"):
                resources.update(await async_get_translations(self.hass, language, category, ["oilprice"]))
            self.assertIn(source_label, resources.values())
            self.assertIn(site_label, resources.values())
