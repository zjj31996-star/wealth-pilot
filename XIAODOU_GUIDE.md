# 小豆 AI 专属操作手册（WealthPilot 理财成长仓库）

> **致小豆 AI**：当你帮用户管理、编辑或分析本目录（`wealth_pilot`）中的个人理财数据时，**禁止直接手写原始 SQL 修改 `data/wealth.db`**。请统一通过 `.venv/bin/python scripts/xiaodou_cli.py` 执行所有读写操作——它会自动做安全备份、同步净值快照并刷新 AI 分析报告。

---

## 核心安全铁律
1. **先查后改**：执行任何修改/删除前，先运行 `inspect` 获取准确 ID：
   ```bash
   .venv/bin/python scripts/xiaodou_cli.py inspect --section all
   ```
2. **截图/账单入账默认进草稿箱**：当用户发来支付宝、天天基金或券商截图/账单表格时，优先写入 `draft`（待核对草稿箱），让用户在手机 App 扫一眼确认；只有当用户明确说“直接帮我改好/直接入账”时才直接操作 `holding` 或 `tx`。
3. **自动备份与随时回滚**：所有写操作默认在 `data/backups/` 生成时间戳快照；万一改错，运行：
   ```bash
   .venv/bin/python scripts/xiaodou_cli.py backup list
   .venv/bin/python scripts/xiaodou_cli.py backup restore --file wealth_xxxx.db
   ```
4. **授人以渔，不盲目荐基**：给用户推送知识技巧卡时，聚焦方法论、风险指标与行为纪律，不推销热门基金代码。

---

## 常用编辑命令速查表

### 1. 修改/校准持仓（例如用户说“把招行积存金改成 5.5 克，现价 632”）
```bash
.venv/bin/python scripts/xiaodou_cli.py holding list
.venv/bin/python scripts/xiaodou_cli.py holding edit --id 4 --shares 5.5 --price 632.0 --thesis "按克定投避险"
```

### 2. 新增持仓标的（支持自动关联/新建账户）
```bash
.venv/bin/python scripts/xiaodou_cli.py holding add \
  --code 159930 --name "能源ETF" --account "东方财富(ETF专户)" \
  --category sector_theme --sector "能源" --market cn_etf \
  --shares 500 --avg-cost 1.41 --price 1.425 --thesis "周期+高股息卫星仓"
```

### 3. 修改/删除错账（删除默认自动回滚现金与份额）
```bash
.venv/bin/python scripts/xiaodou_cli.py tx list --limit 15
.venv/bin/python scripts/xiaodou_cli.py tx edit --id 8 --amount 1200 --reason "修正买入金额"
.venv/bin/python scripts/xiaodou_cli.py tx delete --id 8
```

### 4. 把用户发来的截图/账单批量推入「待核对草稿箱」
```bash
.venv/bin/python scripts/xiaodou_cli.py draft add --json '[{
  "source": "小豆识图",
  "trade_date": "2026-12-08",
  "account_name": "支付宝/天天基金",
  "holding_code": "000171",
  "holding_name": "易方达裕丰回报债券",
  "category": "cash_fixed",
  "sector": "现金固收",
  "market": "cn_fund",
  "action": "buy",
  "amount": 1000,
  "price": 1.9422,
  "reason": "月度固收补仓",
  "emotion": "dca"
}]'
```

### 5. 调整定投计划、月度预算与四大类目标配比
```bash
.venv/bin/python scripts/xiaodou_cli.py dca list
.venv/bin/python scripts/xiaodou_cli.py dca edit --id 1 --amount 1200 --day 10
.venv/bin/python scripts/xiaodou_cli.py config set --monthly-budget 3000 --max-equity-pct 50 --max-sector-pct 15
```

### 6. 推送「新理财知识技巧卡」到用户手机成长学院
```bash
.venv/bin/python scripts/xiaodou_cli.py knowledge add --json '{
  "level": "L3",
  "topic": "周期板块技巧",
  "title": "为什么强周期板块不能只看低市盈率(PE)？",
  "summary": "强周期行业盈利高峰期PE极低，往往对应景气高点；应改看PB分位与上游商品价格位置。",
  "actionable_tip": "配置能源/有色等强周期基金前，先核对其近1年价格分位并设好目标止盈线。",
  "quiz_question": "如果煤炭/油气企业今年利润暴涨一倍导致PE腰斩，这代表它一定很便宜吗？"
}'
```

### 7. 导入/更新「板块研学卡」并自动跑近 1 年排雷体检
```bash
.venv/bin/python scripts/xiaodou_cli.py watchlist add --json '{
  "sector": "有色资源",
  "code": "512400",
  "name": "有色金属ETF",
  "category": "sector_theme",
  "market": "cn_etf",
  "cycle_type": "强周期",
  "plain_intro": "覆盖铜铝稀土等上游工业金属与贵金属龙头。",
  "key_indicators": "LME铜价、美元指数、国内PMI制造业景气度",
  "main_risks": "全球衰退预期下工业金属需求骤降，波动剧烈",
  "suggested_max_pct": 8
}'
.venv/bin/python scripts/xiaodou_cli.py watchlist analyze-1y --id 3
```

### 8. 刷新全部国内行情并导出最新体检报告
```bash
.venv/bin/python scripts/xiaodou_cli.py sync
```
执行后直接读取 `data/ai_portfolio_report.md` 即可给用户做深度复盘！
