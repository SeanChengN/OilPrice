# 简介
抓取最新的油价信息，包括油价涨跌提醒（默认8小时更新一次数据）

数据来源：[金价查询网](https://www.huangjinjiage.cn/oil/)（默认）或[汽油价格网](http://www.qiyoujiage.com/)（旧来源）。

## 1.2.0 来源切换与精简提示

在“设置 → 设备与服务 → Oil Price → 选项”选择“数据来源”和“提示显示”。新建配置也提供相同选项，支持简体中文和英文。已有配置默认继续使用金价查询网，提示改为精简模式，无需重新添加集成。

- 来源切换同时作用于四档价格、调价时间和提示，不跨站混合或自动回退。不同网站的价格和预测可能不同；所选来源不可用时显示不可用，不将旧来源缓存标为新来源。
- 精简模式只提取网站明确给出的国内调价结论，去掉国际行情、统计过程及重复时间。例如“预计油价下调25元/吨，处于搁浅调整范围。”不自行计算涨跌幅。原文方向矛盾时明确提示核对，不能可靠提取时提示查看完整原文。
- 总览 `tips` 按所选模式显示，`tips_full` 始终保存完整提示文本；`source` 和 `source_url` 表示实际来源。四个数值实体不附加长文本属性。原卡片读取 `tips` 的模板继续可用。
- 修复新网页“本次国内成品油价调整窗口”识别；“本次”“下次”均保留网页原意。旧来源支持原通知区和陕西旧代码映射，使用 HTTP 地址。
- 切换选项自动重载并获取一次。五个实体的名称、ID、唯一身份、已有历史和默认 8 小时更新周期保持稳定。

YAML 平台可选配置（省略时为 `huangjinjiage` + `concise`）：

```yaml
sensor:
  - platform: oilprice
    name: 油价
    region: zhejiang
    source: qiyoujiage  # huangjinjiage 或 qiyoujiage
    tips_mode: concise  # concise 或 full
```

已有界面配置按“选项 → 原配置 → 默认值”读取设置。查看完整提示可使用 `{{ state_attr('sensor.you_jie', 'tips_full') }}`，其中实体 ID 请替换为自己的总览实体。

## 1.1.0 独立价格实体

- 每份配置提供原有总览以及 92、95、98 号汽油和 0 号柴油四个价格实体，默认全部启用。总览名称、实体 ID、状态及属性保留，现有 Markdown 卡片无需修改。
- 新实体名称为“配置名称 + 油品名称”，提供数值、`元/升` 单位和 `measurement` 状态类，可用于原生历史图、数值阈值自动化和长期统计。建议显示两位小数；统计从升级后开始，不回填旧属性历史。
- 五个实体共享一次网页抓取，正常每 8 小时更新一次；手动刷新经过 1 秒合并窗口，批量刷新五个实体不会请求五次。同步网络操作在执行器运行，请求超时仍为 10 秒。
- 某档缺失时该价格实体显示 `unknown`，其他档位继续正常；整体抓取失败时五个实体不可用，总览保留上次价格及错误供诊断，下次成功后统一恢复。首次联网失败也会加载集成并创建不可用实体。
- 界面配置的四个新实体归属同一地区配置设备，可分别重命名或禁用。旧总览不补加唯一身份，以保留旧 ID；YAML 配置不强制迁移、不注册设备，新价格实体以地区和配置名称建立身份。修改 YAML 名称或地区会改变新实体身份。

可在仪表盘的原生实体卡片或历史图卡片中选择新价格实体，不需要创建模板传感器。实际实体 ID 以“设置 → 设备与服务 → 实体”为准；总览仍可使用文末模板。

## 1.0.2 网页兼容修复

- 参考 [cheny95/oilprice-for-homeassistant 的纵向价格表修复](https://github.com/cheny95/oilprice-for-homeassistant/commit/d8d591cf06f663e3e2e88f27548c621e9e85dc06)，迁移数据源并兼容纵向、横向价格表。
- 保留原有单传感器、实体名称、YAML/界面配置和默认 8 小时更新周期；`92`、`95`、`98`、`0`、`update_time`、`tips`、`status` 属性及下方仪表盘模板继续可用。
- 陕西旧地区代码 `shanxi-3` 自动映射到新数据源的 `shanxisheng`，无需修改已有配置；山西仍为 `shanxi`。
- 状态继续显示下次调价信息，`tips` 展示最新消息正文。某档油价缺失时该属性为空，不沿用上次价格；调价时间缺失时显示“暂无调价时间信息”。
- 请求失败或页面无有效价格时，实体不可用并保留上次油价供诊断，`status` 为 `offline`、`error` 提供原因；下次获取成功后恢复并清除错误。价格和提示以新数据源为准。

开发验证：安装 `requests`、`beautifulsoup4`、`voluptuous` 后运行 `python -m unittest discover -s tests -v`。普通 Python 环境只运行解析测试并明确跳过实体测试；完整验收必须在已安装 Home Assistant 的独立 Python 进程中执行同一命令，使用真实协调器、实体和配置条目，网络请求用固定数据替换。测试源码应放在临时目录，不放入运行中的 `custom_components`；运行服务验收另外执行。

# 安装
1 手动安装，放入 <config directory>/custom_components/ 目录
  
2 hacs安装 CUSTOM REPOSITORIES中填入：https://github.com/SeanChengN/OilPrice

# 配置
在“设置” --> “集成”界面中，搜索“Oil Price”添加

# 前台界面
原始的界面是这样的

![avatar](https://github.com/SeanChengN/OilPrice/blob/master/2.PNG)

~~建议采用[markdown-mod](https://github.com/thomasloven/lovelace-markdown-mod )进行展示，效果是这样的~~
最新的Lovelace-ui已经集成了markdown控件，格式所有区别

![avatar](https://github.com/SeanChengN/OilPrice/blob/master/1.PNG)

list-card 的lovelace-ui配置：
```
    cards:
      - content: >
          <ha-icon icon="mdi:update"></ha-icon> [[
          sensor.zui_xin_you_jie.attributes.update_time ]]

          ##  <center>92#<ha-icon icon="mdi:gas-station"></ha-icon>  <font
          color=#ea4335>[[ sensor.zui_xin_you_jie.attributes.92# ]]
          </font>&nbsp; &nbsp; &nbsp;  &nbsp;  &nbsp;  &nbsp;  &nbsp;  95#
          <ha-icon icon="mdi:gas-station"></ha-icon>  <font color=#fbbc05> [[
          sensor.zui_xin_you_jie.attributes.95# ]] </font> <p> 98#<ha-icon
          icon="mdi:gas-station"></ha-icon> <font color=#4285f4> [[
          sensor.zui_xin_you_jie.attributes.98# ]]</font>&nbsp;  &nbsp; 
          &nbsp;  &nbsp;  &nbsp;  &nbsp;  &nbsp; 0#柴<ha-icon
          icon="mdi:gas-station"></ha-icon> <font color=#34a853> [[
          sensor.zui_xin_you_jie.attributes.0# ]] </font></center>

          - [[ sensor.zui_xin_you_jie.state ]]  

          - [[ sensor.zui_xin_you_jie.attributes.tips ]]
        title: 浙江油价
        type: markdown
```
新版的配置：
```yaml
        cards:
          - type: markdown
            content: >
              <ha-icon icon="mdi:update"></ha-icon> {{
              state_attr('sensor.zui_xin_you_jie', 'update_time')}} 

              ##  <center>92#<ha-icon icon="mdi:gas-station"></ha-icon>  <font
              color=#ea4335> {{ state_attr('sensor.zui_xin_you_jie', '92')}}
              </font>&nbsp; &nbsp; &nbsp;  &nbsp;  &nbsp;  &nbsp;  &nbsp;95#
              <ha-icon icon="mdi:gas-station"></ha-icon>  <font color=#fbbc05> 
              {{ state_attr('sensor.zui_xin_you_jie', '95')}} </font> <p> 98#
              <ha-icon icon="mdi:gas-station"></ha-icon> <font color=#4285f4> 
              {{ state_attr('sensor.zui_xin_you_jie', '98')}}</font>&nbsp; 
              &nbsp;  &nbsp;  &nbsp;  &nbsp;  &nbsp;  &nbsp; 0#柴油<ha-icon
              icon="mdi:gas-station"></ha-icon> <font color=#34a853>  {{
              state_attr('sensor.zui_xin_you_jie', '0')}} </font></center> 

              - {{ states('sensor.zui_xin_you_jie') }} 

              - {{ state_attr('sensor.zui_xin_you_jie', 'tips')}}
```

## 许可证

本项目采用 [GNU 通用公共许可证第 3 版或更高版本](LICENSE)（GPL-3.0-or-later）授权。
