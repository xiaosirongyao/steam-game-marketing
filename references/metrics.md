# 统计口径与数据边界

在「连接平台」打开官方 Steamworks，选游戏 → 营销与曝光 → UTM 分析。需要查看营销流量数据权限。导出每日 CSV，保留日期、来源、媒介、活动、内容、总访问量、跟踪访问量、愿望单和购买列。每日文件可能有多行设备，同日同 UTM 会合并。重新导入同口径会更新。避免交替导入不同筛选范围的重叠表。区域汇总表、完整销售报表和愿望单库存不是该导入器的数据源。缺失跟踪列显示为未知。

社媒 CSV 表头使用 date,platform,campaign,content_id,impressions,clicks,spend。渠道和内容编号必须与 UTM 一致。未提供的社交数据不能解释为真实零，花费统一币种。GET /api/analytics/summary?days=28 可加 platform、game_id 和 content。跟踪口径使用 totals.tracked_rate，wishlist_rate 是总访问口径。POST /api/reports/daily 及 /api/reports/weekly 生成 Markdown。周报默认最近七个完整 UTC 日。可从营销分析页下载。

Steam 归因限于可追踪的活动。最近四天数据可能尚未结算。对照同周期、同渠道、相近曝光的不同素材。报告观察、样本量、限制和下一个实验。不要将点击直接计为有效访问或认为全站新增都来自某视频。

[Steamworks UTM](https://partner.steamgames.com/doc/marketing/utm_analytics) · [Wishlist reports](https://partner.steamgames.com/doc/marketing/wishlist)
