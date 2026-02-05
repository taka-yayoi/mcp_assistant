# Databricks notebook source
# MAGIC %md
# MAGIC # UC関数のセットアップ: Databricks Assistant MCP デモ
# MAGIC
# MAGIC ## このデモの目的
# MAGIC
# MAGIC Databricks AssistantにUC関数をMCPサーバーとして公開することで、
# MAGIC **ビジネスロジックがカプセル化されたツールを、SQLを書けないユーザーが自然言語で安全に利用できる**
# MAGIC ことを示します。
# MAGIC
# MAGIC ## なぜUC関数 × MCP なのか
# MAGIC
# MAGIC 「売上」の計算一つとっても、以下のようなビジネスルールが必要です:
# MAGIC - 返品・キャンセル済み注文は除外する
# MAGIC - 割引適用後の金額で計算する
# MAGIC - 商品カテゴリに応じた税率(標準税率10%、軽減税率8%)を適用する
# MAGIC
# MAGIC これらのルールをUC関数に閉じ込めておけば:
# MAGIC - ビジネスユーザーが間違ったSQLで売上を過大/過小計上するリスクがなくなる
# MAGIC - 「売上」の定義が組織全体で統一される
# MAGIC - UCのACL・リネージ・監査ログでガバナンスが効く
# MAGIC
# MAGIC ## 作成する関数
# MAGIC
# MAGIC | 関数 | カプセル化されるビジネスルール |
# MAGIC |------|------------------------------|
# MAGIC | `net_sales` | 返品除外・割引適用・税込みの「正味売上」の定義 |
# MAGIC | `monthly_kpi` | 経営会議で使うKPI群の公式な算出方法 |
# MAGIC | `product_profitability` | 粗利 = 割引後税抜売上 - 仕入原価 という経理基準 |
# MAGIC | `target_achievement` | 予実管理で「実績」に使う売上定義の統一 |

# COMMAND ----------

# MAGIC %md
# MAGIC ## 0. 設定
# MAGIC
# MAGIC デモ用のカタログとスキーマを指定します。環境に合わせて変更してください。
# MAGIC 以降のすべてのセルはこの変数を参照するため、ここだけ変更すれば動作します。

# COMMAND ----------

CATALOG = "takaakiyayoi_catalog"
SCHEMA = "mcp_demo"
S = f"{CATALOG}.{SCHEMA}"

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {S}")
spark.sql(f"USE {S}")
print(f"使用するスキーマ: {S}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. サンプルデータの作成
# MAGIC
# MAGIC ECサイトのデータを5テーブル構成で作成します。
# MAGIC 軽減税率対象カテゴリ(食品・飲料)を含め、売上計算にビジネスルールが必要なデータにしています。

# COMMAND ----------

from datetime import datetime, timedelta
import random

random.seed(42)

# --- products(原価を含む) ---
products_data = [
    (1, "ノートPC", "電子機器", 89800, 54000),
    (2, "ワイヤレスマウス", "電子機器", 3980, 1500),
    (3, "USBハブ", "電子機器", 2480, 900),
    (4, "モニター 27インチ", "電子機器", 45800, 28000),
    (5, "キーボード", "電子機器", 12800, 5000),
    (6, "デスクチェア", "家具", 34800, 18000),
    (7, "デスクライト", "家具", 5980, 2500),
    (8, "ブックスタンド", "文具", 1280, 400),
    (9, "ノート 5冊セット", "文具", 680, 200),
    (10, "ペンセット", "文具", 1980, 600),
    (11, "コーヒー豆 1kg", "食品", 2480, 1200),
    (12, "ナッツ詰め合わせ", "食品", 1580, 700),
    (13, "チョコレートギフト", "食品", 3280, 1500),
    (14, "ミネラルウォーター 24本", "飲料", 2980, 1800),
    (15, "緑茶ペットボトル 24本", "飲料", 3480, 2100),
]

spark.createDataFrame(
    products_data,
    ["product_id", "product_name", "category", "list_price", "cost_price"],
).write.mode("overwrite").saveAsTable("products")

# --- category_tax_rates(標準税率10%、食品・飲料は軽減税率8%) ---
tax_data = [
    ("電子機器", 0.10),
    ("家具", 0.10),
    ("文具", 0.10),
    ("食品", 0.08),
    ("飲料", 0.08),
]

spark.createDataFrame(
    tax_data, ["category", "tax_rate"]
).write.mode("overwrite").saveAsTable("category_tax_rates")

# --- orders(ステータスにreturned/cancelledを含む) ---
orders = []
order_items = []
item_id = 1
base_date = datetime(2025, 1, 1)

for order_id in range(1, 501):
    order_date = base_date + timedelta(days=random.randint(0, 180))
    customer_id = random.randint(1, 100)
    region = random.choice(["東京", "大阪", "名古屋", "福岡", "札幌"])

    r = random.random()
    if r < 0.75:
        status = "confirmed"
    elif r < 0.85:
        status = "shipped"
    elif r < 0.95:
        status = "returned"
    else:
        status = "cancelled"

    orders.append((order_id, order_date, customer_id, region, status))

    num_items = random.randint(1, 3)
    selected_products = random.sample(range(1, 16), num_items)
    for pid in selected_products:
        quantity = random.randint(1, 5)
        unit_price = [p[3] for p in products_data if p[0] == pid][0]
        discount_rate = random.choice([0.0, 0.0, 0.0, 0.05, 0.10, 0.15, 0.20])
        order_items.append(
            (item_id, order_id, pid, quantity, unit_price, float(discount_rate))
        )
        item_id += 1

spark.createDataFrame(
    orders, ["order_id", "order_date", "customer_id", "region", "status"]
).write.mode("overwrite").saveAsTable("orders")

spark.createDataFrame(
    order_items,
    ["item_id", "order_id", "product_id", "quantity", "unit_price", "discount_rate"],
).write.mode("overwrite").saveAsTable("order_items")

# --- monthly_targets(リージョン別月次売上目標) ---
regions = ["東京", "大阪", "名古屋", "福岡", "札幌"]
region_weights = {"東京": 1.5, "大阪": 1.2, "名古屋": 0.9, "福岡": 0.8, "札幌": 0.7}
base_target = 3000000

targets = []
for month in range(1, 7):
    year_month = f"2025-{month:02d}"
    for region in regions:
        target = int(
            base_target * region_weights[region] * (1 + random.uniform(-0.1, 0.1))
        )
        targets.append((year_month, region, target))

spark.createDataFrame(
    targets, ["year_month", "region", "target_amount"]
).write.mode("overwrite").saveAsTable("monthly_targets")

for t in ["products", "category_tax_rates", "orders", "order_items", "monthly_targets"]:
    print(f"{t}: {spark.table(t).count()} 行")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. UC関数の作成
# MAGIC
# MAGIC 各関数のCOMMENTがアシスタントへのツール説明になります。
# MAGIC ビジネスルールが何か、なぜこの関数を使うべきかが伝わるように記述しています。

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2-1. net_sales: 正味売上
# MAGIC
# MAGIC **カプセル化するルール:**
# MAGIC - `status IN ('confirmed', 'shipped')` のみが有効注文(返品・キャンセル除外)
# MAGIC - `discount_rate` を適用した割引後金額で計算
# MAGIC - `category_tax_rates` の税率を適用(食品・飲料は軽減税率8%、他は10%)
# MAGIC
# MAGIC **関数がないと起こる問題:**
# MAGIC 返品済み注文を含めて売上を計算してしまう、税率を一律10%で計算してしまう、等

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE FUNCTION {S}.net_sales(
    start_date STRING COMMENT '集計開始日(YYYY-MM-DD形式)',
    end_date STRING COMMENT '集計終了日(YYYY-MM-DD形式)',
    region_filter STRING COMMENT 'リージョン名(東京, 大阪, 名古屋, 福岡, 札幌)。全リージョンを集計する場合は ALL を指定'
)
RETURNS TABLE (
    region STRING,
    gross_sales BIGINT,
    discount_amount BIGINT,
    tax_amount BIGINT,
    net_sales_amount BIGINT,
    valid_order_count BIGINT
)
COMMENT '正味売上をリージョン別に算出します。返品・キャンセル済み注文を除外し、商品ごとの割引率を適用後、カテゴリ別税率(標準10%/軽減8%)で税込み金額を計算します。これが当社の「売上」の公式定義です。'
RETURN
    SELECT
        o.region,
        CAST(SUM(oi.quantity * oi.unit_price) AS BIGINT) AS gross_sales,
        CAST(SUM(oi.quantity * oi.unit_price * oi.discount_rate) AS BIGINT) AS discount_amount,
        CAST(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate) * ct.tax_rate) AS BIGINT) AS tax_amount,
        CAST(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate) * (1 + ct.tax_rate)) AS BIGINT) AS net_sales_amount,
        COUNT(DISTINCT o.order_id) AS valid_order_count
    FROM {S}.orders o
    JOIN {S}.order_items oi ON o.order_id = oi.order_id
    JOIN {S}.products p ON oi.product_id = p.product_id
    JOIN {S}.category_tax_rates ct ON p.category = ct.category
    WHERE o.status IN ('confirmed', 'shipped')
      AND o.order_date BETWEEN start_date AND end_date
      AND (region_filter = 'ALL' OR o.region = region_filter)
    GROUP BY o.region
    ORDER BY net_sales_amount DESC
""")
print("✅ net_sales")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2-2. monthly_kpi: 月次KPIレポート
# MAGIC
# MAGIC **カプセル化するルール:**
# MAGIC - 正味売上は `net_sales` と同じ定義(返品除外・割引・税率適用)
# MAGIC - 客単価 = 正味売上 ÷ ユニーク顧客数(注文数ではない)
# MAGIC - 返品率 = 返品注文数 ÷ 全注文数(キャンセルも分母に含む)
# MAGIC
# MAGIC **関数がないと起こる問題:**
# MAGIC 部門ごとにKPIの定義がバラバラになり、経営会議で数字が合わない

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE FUNCTION {S}.monthly_kpi(
    year_month STRING COMMENT '対象年月(YYYY-MM形式、例: 2025-01)'
)
RETURNS TABLE (
    kpi_name STRING,
    kpi_value STRING
)
COMMENT '指定月の主要KPI(正味売上・有効注文数・客単価・返品率)を返します。すべての指標は経営会議で承認された公式定義に基づいて算出されます。客単価はユニーク顧客数ベース、返品率は全注文数ベースです。'
RETURN
    WITH order_sales AS (
        SELECT
            o.order_id,
            o.customer_id,
            o.status,
            SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate) * (1 + ct.tax_rate)) AS order_net_sales
        FROM {S}.orders o
        JOIN {S}.order_items oi ON o.order_id = oi.order_id
        JOIN {S}.products p ON oi.product_id = p.product_id
        JOIN {S}.category_tax_rates ct ON p.category = ct.category
        WHERE DATE_FORMAT(o.order_date, 'yyyy-MM') = year_month
        GROUP BY o.order_id, o.customer_id, o.status
    )
    SELECT kpi_name, kpi_value FROM (
        SELECT
            '正味売上' AS kpi_name,
            CONCAT('¥', FORMAT_NUMBER(
                SUM(CASE WHEN status IN ('confirmed', 'shipped') THEN order_net_sales ELSE 0 END), 0
            )) AS kpi_value,
            1 AS sort_order
        FROM order_sales
        UNION ALL
        SELECT
            '有効注文数',
            CAST(COUNT(CASE WHEN status IN ('confirmed', 'shipped') THEN order_id END) AS STRING),
            2
        FROM order_sales
        UNION ALL
        SELECT
            '客単価(ユニーク顧客ベース)',
            CONCAT('¥', FORMAT_NUMBER(
                SUM(CASE WHEN status IN ('confirmed', 'shipped') THEN order_net_sales ELSE 0 END)
                / NULLIF(COUNT(DISTINCT CASE WHEN status IN ('confirmed', 'shipped') THEN customer_id END), 0)
            , 0)),
            3
        FROM order_sales
        UNION ALL
        SELECT
            '返品率',
            CONCAT(CAST(ROUND(
                COUNT(CASE WHEN status = 'returned' THEN order_id END) * 100.0
                / NULLIF(COUNT(*), 0)
            , 1) AS STRING), '%'),
            4
        FROM order_sales
    )
    ORDER BY sort_order
""")
print("✅ monthly_kpi")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2-3. product_profitability: 商品別収益性
# MAGIC
# MAGIC **カプセル化するルール:**
# MAGIC - 売上は割引後・税抜で計算(税込みで粗利を出すと経理基準に合わない)
# MAGIC - 原価は `products.cost_price × quantity`
# MAGIC - 粗利率 = (売上 - 原価) ÷ 売上 × 100
# MAGIC
# MAGIC **関数がないと起こる問題:**
# MAGIC 税込み金額で粗利を計算してしまい、正しい収益性が見えない

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE FUNCTION {S}.product_profitability(
    category_filter STRING COMMENT '商品カテゴリ名(電子機器, 家具, 文具, 食品, 飲料)。全カテゴリの場合は ALL を指定',
    start_date STRING COMMENT '集計開始日(YYYY-MM-DD形式)',
    end_date STRING COMMENT '集計終了日(YYYY-MM-DD形式)'
)
RETURNS TABLE (
    product_name STRING,
    category STRING,
    revenue BIGINT,
    cost BIGINT,
    gross_profit BIGINT,
    gross_margin_pct DOUBLE
)
COMMENT '商品別の収益性を分析します。粗利は「割引後税抜売上 - 仕入原価」で計算します(経理部門の公式基準)。返品・キャンセル済み注文は除外されます。粗利率が低い商品の特定や、カテゴリ別の収益構造の把握に使います。'
RETURN
    SELECT
        p.product_name,
        p.category,
        CAST(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate)) AS BIGINT) AS revenue,
        CAST(SUM(oi.quantity * p.cost_price) AS BIGINT) AS cost,
        CAST(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate))
             - SUM(oi.quantity * p.cost_price) AS BIGINT) AS gross_profit,
        ROUND(
            (SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate)) - SUM(oi.quantity * p.cost_price))
            / NULLIF(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate)), 0) * 100
        , 1) AS gross_margin_pct
    FROM {S}.orders o
    JOIN {S}.order_items oi ON o.order_id = oi.order_id
    JOIN {S}.products p ON oi.product_id = p.product_id
    WHERE o.status IN ('confirmed', 'shipped')
      AND o.order_date BETWEEN start_date AND end_date
      AND (category_filter = 'ALL' OR p.category = category_filter)
    GROUP BY p.product_name, p.category
    ORDER BY gross_profit DESC
""")
print("✅ product_profitability")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2-4. target_achievement: 予実管理
# MAGIC
# MAGIC **カプセル化するルール:**
# MAGIC - 「実績」は `net_sales` と同じ定義(返品除外・割引・税込み)で算出
# MAGIC - 目標と実績で「売上」の定義が一致していることを保証する
# MAGIC
# MAGIC **関数がないと起こる問題:**
# MAGIC 目標設定時と実績集計時で異なるSQLを使い、達成率の数字が信頼できない

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE FUNCTION {S}.target_achievement(
    year_month STRING COMMENT '対象年月(YYYY-MM形式、例: 2025-01)'
)
RETURNS TABLE (
    region STRING,
    target_amount BIGINT,
    actual_amount BIGINT,
    achievement_rate DOUBLE,
    gap BIGINT
)
COMMENT '月次売上目標に対する実績と達成率をリージョン別に返します。実績は正味売上の公式定義(返品・キャンセル除外、割引後、税込み)で算出されるため、目標と同じ基準で比較できます。'
RETURN
    WITH actual AS (
        SELECT
            o.region,
            CAST(SUM(oi.quantity * oi.unit_price * (1 - oi.discount_rate) * (1 + ct.tax_rate)) AS BIGINT) AS actual_amount
        FROM {S}.orders o
        JOIN {S}.order_items oi ON o.order_id = oi.order_id
        JOIN {S}.products p ON oi.product_id = p.product_id
        JOIN {S}.category_tax_rates ct ON p.category = ct.category
        WHERE o.status IN ('confirmed', 'shipped')
          AND DATE_FORMAT(o.order_date, 'yyyy-MM') = year_month
        GROUP BY o.region
    )
    SELECT
        t.region,
        t.target_amount,
        COALESCE(a.actual_amount, 0) AS actual_amount,
        ROUND(COALESCE(a.actual_amount, 0) * 100.0 / t.target_amount, 1) AS achievement_rate,
        COALESCE(a.actual_amount, 0) - t.target_amount AS gap
    FROM {S}.monthly_targets t
    LEFT JOIN actual a ON t.region = a.region
    WHERE t.year_month = year_month
    ORDER BY achievement_rate DESC
""")
print("✅ target_achievement")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. 作成した関数の確認

# COMMAND ----------

display(spark.sql(f"""
    SELECT routine_name, comment
    FROM system.information_schema.routines
    WHERE routine_catalog = '{CATALOG}'
      AND routine_schema = '{SCHEMA}'
    ORDER BY routine_name
"""))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. 動作テスト

# COMMAND ----------

# MAGIC %md
# MAGIC ### 正味売上(2025年Q1、全リージョン)

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {S}.net_sales('2025-01-01', '2025-03-31', 'ALL')"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### 月次KPI(2025年1月)

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {S}.monthly_kpi('2025-01')"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### 商品別収益性(全カテゴリ、2025年上半期)

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {S}.product_profitability('ALL', '2025-01-01', '2025-06-30')"))

# COMMAND ----------

# MAGIC %md
# MAGIC ### 予実管理(2025年3月)

# COMMAND ----------

display(spark.sql(f"SELECT * FROM {S}.target_achievement('2025-03')"))

# COMMAND ----------

# MAGIC %md
# MAGIC ## ✅ セットアップ完了
# MAGIC
# MAGIC | 関数 | 引数 | カプセル化されるルール |
# MAGIC |------|------|----------------------|
# MAGIC | `net_sales` | 開始日, 終了日, リージョン | 返品除外・割引適用・カテゴリ別税率の売上定義 |
# MAGIC | `monthly_kpi` | 年月 | KPI群の公式算出方法(客単価=ユニーク顧客ベース等) |
# MAGIC | `product_profitability` | カテゴリ, 開始日, 終了日 | 粗利 = 割引後税抜売上 - 仕入原価(経理基準) |
# MAGIC | `target_achievement` | 年月 | 予実で使う実績値をnet_salesと同一定義で算出 |
# MAGIC
# MAGIC 次のステップ: **02_assistant_mcp_demo_guide** に進み、MCPサーバーとして接続します。
