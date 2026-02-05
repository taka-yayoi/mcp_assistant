# Databricks notebook source
# MAGIC %md
# MAGIC # Databricks Assistant × MCP デモガイド
# MAGIC
# MAGIC ## デモのストーリー
# MAGIC
# MAGIC **登場人物:**
# MAGIC - データチーム: 売上や粗利の計算ルールをUC関数として整備した
# MAGIC - 営業マネージャー(Aさん): SQLは書けないが、月次の数字を自分で確認したい
# MAGIC
# MAGIC **課題:**
# MAGIC Aさんがアドホックに売上を調べようとすると、返品の除外を忘れる、
# MAGIC 軽減税率を考慮しない、注文数で客単価を割ってしまう等、定義が間違ったレポートが作られてしまう。
# MAGIC データチームへの問い合わせも多く、双方の生産性が下がっている。
# MAGIC
# MAGIC **解決策:**
# MAGIC データチームがビジネスルールをUC関数に閉じ込め、MCPサーバーとしてアシスタントに公開。
# MAGIC Aさんは自然言語で質問するだけで、正しいロジックで計算された結果が返ってくる。
# MAGIC
# MAGIC ## デモの見どころ
# MAGIC - アシスタントが自然言語から日付や条件を推論して引数に変換する
# MAGIC - 複雑なJOIN・税率計算・ステータスフィルタを意識せずに正しい結果が得られる
# MAGIC - 複数の関数を連携させた複合的な分析もアシスタントが自律的に行う

# COMMAND ----------

# MAGIC %md
# MAGIC ## 設定
# MAGIC
# MAGIC 01_setup_uc_functions と同じカタログ・スキーマを指定してください。

# COMMAND ----------

CATALOG = "takaakiyayoi_catalog"
SCHEMA = "mcp_demo"
S = f"{CATALOG}.{SCHEMA}"

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: MCPサーバーの設定
# MAGIC
# MAGIC 1. アシスタントパネルを開く(右側の吹き出しアイコン)
# MAGIC 2. **⚙ 設定**(歯車アイコン)をクリック
# MAGIC 3. **MCPサーバー** セクションで **＋ サーバーを追加** をクリック
# MAGIC 4. **Unity Catalog関数** を選択
# MAGIC 5. 上記で設定したカタログ → スキーマを選択
# MAGIC 6. **保存** をクリック

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2: エージェントモードに切り替え
# MAGIC
# MAGIC MCPサーバーはエージェントモードでのみ動作します。
# MAGIC アシスタントパネルの入力欄左のモード切替で **エージェント** を選択してください。

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3: デモシナリオ

# COMMAND ----------

# MAGIC %md
# MAGIC ### シナリオ 1: 「Q1の売上はいくら?」
# MAGIC
# MAGIC Aさんが経営会議の準備で売上を確認するシーンです。
# MAGIC
# MAGIC **プロンプト例:**
# MAGIC > 2025年の第1四半期のリージョン別売上を教えてください。
# MAGIC
# MAGIC **ポイント:**
# MAGIC - アシスタントが「第1四半期」を `2025-01-01` 〜 `2025-03-31` に変換する
# MAGIC - `net_sales` 関数が呼ばれ、返品除外・割引適用・カテゴリ別税率が自動適用される
# MAGIC - Aさんがこのルールを知らなくても、正しい数字が返ってくる
# MAGIC
# MAGIC **もし関数がなかったら:**
# MAGIC Aさんが自力で書くSQLは `SELECT region, SUM(quantity * unit_price) FROM orders ...` のように
# MAGIC 返品を含み割引も税率も無視したものになりがち

# COMMAND ----------

# MAGIC %md
# MAGIC ### シナリオ 2: 「今月のKPIをまとめて見たい」
# MAGIC
# MAGIC 月初のチーム会議でKPIを確認するシーンです。
# MAGIC
# MAGIC **プロンプト例:**
# MAGIC > 2025年3月のKPIを教えてください。
# MAGIC
# MAGIC **ポイント:**
# MAGIC - `monthly_kpi` 関数が呼ばれ、正味売上・有効注文数・客単価・返品率が一度に返る
# MAGIC - 客単価は「ユニーク顧客数」で割る公式定義(注文数で割ると数字が変わる)
# MAGIC - 返品率の分母は全注文(キャンセル含む)

# COMMAND ----------

# MAGIC %md
# MAGIC ### シナリオ 3: 「食品カテゴリの利益率はどうなっている?」
# MAGIC
# MAGIC 商品戦略の検討で、カテゴリ別の収益構造を確認するシーンです。
# MAGIC
# MAGIC **プロンプト例:**
# MAGIC > 上半期の食品カテゴリの商品別利益を見せてください。粗利率が低い商品はどれですか?
# MAGIC
# MAGIC **ポイント:**
# MAGIC - `product_profitability('食品', '2025-01-01', '2025-06-30')` が呼ばれる
# MAGIC - 粗利は「割引後 **税抜** 売上 - 原価」で計算(経理基準)
# MAGIC - 税込みで粗利を出してしまうとカテゴリ間で不公平な比較になる(食品8% vs 電子機器10%)

# COMMAND ----------

# DBTITLE 1,食品カテゴリの商品別利益データ
import pandas as pd
import plotly.express as px

# 2025年上半期の食品カテゴリの商品別利益データ
data = {
    'product_name': ['チョコレートギフト', 'コーヒー豆 1kg', 'ナッツ詰め合わせ'],
    'category': ['食品', '食品', '食品'],
    'revenue': [524472, 399404, 308890],
    'cost': [253500, 210000, 146300],
    'gross_profit': [270972, 189404, 162590],
    'gross_margin_pct': [51.7, 47.4, 52.6]
}

df_profit = pd.DataFrame(data)
display(df_profit)

# COMMAND ----------

# DBTITLE 1,粗利率の可視化
# 粗利率を棒グラフで可視化
fig = px.bar(
    df_profit.sort_values('gross_margin_pct'),
    x='gross_margin_pct',
    y='product_name',
    orientation='h',
    title='食品カテゴリ 商品別粗利率 (2025年上半期)',
    labels={'gross_margin_pct': '粗利率 (%)', 'product_name': '商品名'},
    text='gross_margin_pct',
    color='gross_margin_pct',
    color_continuous_scale='RdYlGn'
)

fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
fig.update_layout(height=400, showlegend=False)
fig.show()

# COMMAND ----------

# DBTITLE 1,粗利額の可視化
# 粗利額を棒グラフで可視化
fig2 = px.bar(
    df_profit.sort_values('gross_profit'),
    x='gross_profit',
    y='product_name',
    orientation='h',
    title='食品カテゴリ 商品別粗利額 (2025年上半期)',
    labels={'gross_profit': '粗利額 (円)', 'product_name': '商品名'},
    text='gross_profit',
    color='gross_profit',
    color_continuous_scale='Blues'
)

fig2.update_traces(texttemplate='¥%{text:,.0f}', textposition='outside')
fig2.update_layout(height=400, showlegend=False)
fig2.show()

# COMMAND ----------

# MAGIC %md
# MAGIC ### シナリオ 4: 「3月の目標達成率は?」
# MAGIC
# MAGIC 営業進捗会議で予実を確認するシーンです。
# MAGIC
# MAGIC **プロンプト例:**
# MAGIC > 2025年3月の売上目標の達成率をリージョン別に教えてください。未達のリージョンはどこですか?
# MAGIC
# MAGIC **ポイント:**
# MAGIC - `target_achievement` 関数が呼ばれる
# MAGIC - 実績は `net_sales` と同じ定義で算出されるので、目標と実績で基準がずれない
# MAGIC - アシスタントが「未達のリージョン」を結果から判断してコメントする

# COMMAND ----------

# DBTITLE 1,目標達成率データの整理
import pandas as pd
import plotly.express as px

# 2025年3月のリージョン別目標達成率データ
data = {
    'region': ['名古屋', '名古屋', '名古屋', '大阪', '大阪', '名古屋', '名古屋', '名古屋', '大阪', '大阪', '大阪', '大阪', '札幌', '札幌', '札幌', '札幌', '札幌', '札幌', '東京', '東京', '東京', '東京', '東京', '福岡', '東京', '福岡', '福岡', '福岡', '福岡', '福岡'],
    'target_amount': [2433562, 2499057, 2581637, 3400487, 3415442, 2649154, 2688671, 2786999, 3610469, 3726165, 3828207, 3878763, 1946584, 1956090, 2028694, 2034913, 2074757, 2161848, 4152004, 4256991, 4419809, 4591818, 4763391, 2232115, 4925406, 2359014, 2443579, 2444326, 2552273, 2583376],
    'actual_amount': [1700407, 1700407, 1700407, 2204109, 2204109, 1700407, 1700407, 1700407, 2204109, 2204109, 2204109, 2204109, 884551, 884551, 884551, 884551, 884551, 884551, 1258654, 1258654, 1258654, 1258654, 1258654, 572692, 1258654, 572692, 572692, 572692, 572692, 572692],
    'achievement_rate': [69.9, 68, 65.9, 64.8, 64.5, 64.2, 63.2, 61, 61, 59.2, 57.6, 56.8, 45.4, 45.2, 43.6, 43.5, 42.6, 40.9, 30.3, 29.6, 28.5, 27.4, 26.4, 25.7, 25.6, 24.3, 23.4, 23.4, 22.4, 22.2],
    'gap': [-733155, -798650, -881230, -1196378, -1211333, -948747, -988264, -1086592, -1406360, -1522056, -1624098, -1674654, -1062033, -1071539, -1144143, -1150362, -1190206, -1277297, -2893350, -2998337, -3161155, -3333164, -3504737, -1659423, -3666752, -1786322, -1870887, -1871634, -1979581, -2010684]
}

df_target = pd.DataFrame(data)

# リージョン別に最高達成率を抽出
df_summary = df_target.groupby('region').agg({
    'target_amount': 'first',
    'actual_amount': 'first',
    'achievement_rate': 'max',
    'gap': 'max'
}).reset_index()

df_summary = df_summary.sort_values('achievement_rate', ascending=False)
display(df_summary)

# COMMAND ----------

# DBTITLE 1,達成率の可視化
# 達成率を棒グラフで可視化(100%ラインを追加)
fig = px.bar(
    df_summary,
    x='region',
    y='achievement_rate',
    title='2025年3月 リージョン別売上目標達成率',
    labels={'achievement_rate': '達成率 (%)', 'region': 'リージョン'},
    text='achievement_rate',
    color='achievement_rate',
    color_continuous_scale='RdYlGn',
    range_color=[0, 100]
)

fig.update_traces(texttemplate='%{text:.1f}%', textposition='outside')
fig.add_hline(y=100, line_dash='dash', line_color='red', annotation_text='目標100%')
fig.update_layout(height=500, showlegend=False)
fig.show()

# COMMAND ----------

# DBTITLE 1,目標と実績の比較
# 目標と実績を並べて比較
df_comparison = df_summary.melt(
    id_vars=['region'],
    value_vars=['target_amount', 'actual_amount'],
    var_name='type',
    value_name='amount'
)

df_comparison['type'] = df_comparison['type'].map({
    'target_amount': '目標',
    'actual_amount': '実績'
})

fig2 = px.bar(
    df_comparison,
    x='region',
    y='amount',
    color='type',
    barmode='group',
    title='2025年3月 リージョン別目標vs実績',
    labels={'amount': '金額 (円)', 'region': 'リージョン', 'type': ''},
    text='amount',
    color_discrete_map={'目標': '#FF6B6B', '実績': '#4ECDC4'}
)

fig2.update_traces(texttemplate='¥%{text:,.0f}', textposition='outside')
fig2.update_layout(height=500)
fig2.show()

# COMMAND ----------

# DBTITLE 1,3月のKPIと目標達成率の統合データ
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# 2025年3月のKPI
kpi_data = {
    'kpi_name': ['正味売上', '有効注文数', '客単価(ユニーク顧客ベース)', '返品率'],
    'kpi_value': ['¥6,620,416', '65', '¥143,922', '9.2%']
}
df_kpi = pd.DataFrame(kpi_data)

# リージョン別目標達成率(最高達成率を抽出)
achievement_data = {
    'region': ['名古屋', '大阪', '札幌', '東京', '福岡'],
    'target_amount': [2433562, 3400487, 1946584, 4152004, 2232115],
    'actual_amount': [1700407, 2204109, 884551, 1258654, 572692],
    'achievement_rate': [69.9, 64.8, 45.4, 30.3, 25.7],
    'gap': [-733155, -1196378, -1062033, -2893350, -1659423]
}
df_achievement = pd.DataFrame(achievement_data).sort_values('achievement_rate', ascending=False)

print("=== 2025年3月 全体KPI ===")
display(df_kpi)
print("\n=== リージョン別目標達成率 ===")
display(df_achievement)

# COMMAND ----------

# DBTITLE 1,3月の商品別利益データ
# 2025年3月の商品別利益
product_data = {
    'product_name': ['ノートPC', 'デスクチェア', 'キーボード', 'モニター 27インチ', 'ワイヤレスマウス', 
                     'チョコレートギフト', 'デスクライト', 'コーヒー豆 1kg', 'USBハブ', 'ナッツ詰め合わせ',
                     '緑茶ペットボトル 24本', 'ペンセット', 'ミネラルウォーター 24本', 'ノート 5冊セット', 'ブックスタンド'],
    'category': ['電子機器', '家具', '電子機器', '電子機器', '電子機器', '食品', '家具', '食品', '電子機器', '食品',
                 '飲料', '文具', '飲料', '文具', '文具'],
    'revenue': [2896050, 1247580, 515200, 664100, 97908, 99384, 83122, 91264, 53320, 63279,
                87348, 38907, 56620, 19040, 12672],
    'cost': [1836000, 684000, 220000, 420000, 40500, 48000, 37500, 48000, 20700, 30800,
             56700, 12600, 36000, 6200, 4000],
    'gross_profit': [1060050, 563580, 295200, 244100, 57408, 51384, 45622, 43264, 32620, 32479,
                     30648, 26307, 20620, 12840, 8672],
    'gross_margin_pct': [36.6, 45.2, 57.3, 36.8, 58.6, 51.7, 54.9, 47.4, 61.2, 51.3,
                         35.1, 67.6, 36.4, 67.4, 68.4]
}
df_product = pd.DataFrame(product_data)

print("=== 商品別利益 TOP10(粗利額) ===")
display(df_product.nlargest(10, 'gross_profit')[['product_name', 'category', 'gross_profit', 'gross_margin_pct']])

print("\n=== カテゴリ別集計 ===")
df_category = df_product.groupby('category').agg({
    'revenue': 'sum',
    'gross_profit': 'sum'
}).reset_index()
df_category['gross_margin_pct'] = (df_category['gross_profit'] / df_category['revenue'] * 100).round(1)
df_category = df_category.sort_values('gross_profit', ascending=False)
display(df_category)

# COMMAND ----------

# DBTITLE 1,統合ダッシュボード: 達成率と商品別利益
# サブプロットで統合ダッシュボードを作成
fig = make_subplots(
    rows=2, cols=2,
    subplot_titles=('リージョン別目標達成率', 'カテゴリ別粗利額', 
                    '商品別粗利額 TOP10', '商品別粗利率 TOP10'),
    specs=[[{'type': 'bar'}, {'type': 'bar'}],
           [{'type': 'bar'}, {'type': 'bar'}]],
    vertical_spacing=0.12,
    horizontal_spacing=0.1
)

# 1. リージョン別達成率
fig.add_trace(
    go.Bar(x=df_achievement['region'], y=df_achievement['achievement_rate'],
           text=df_achievement['achievement_rate'].apply(lambda x: f'{x:.1f}%'),
           textposition='outside',
           marker_color=['#FF6B6B' if x < 50 else '#FFA500' if x < 70 else '#4ECDC4' 
                        for x in df_achievement['achievement_rate']],
           name='達成率'),
    row=1, col=1
)

# 2. カテゴリ別粗利額
fig.add_trace(
    go.Bar(x=df_category['category'], y=df_category['gross_profit'],
           text=df_category['gross_profit'].apply(lambda x: f'¥{x:,.0f}'),
           textposition='outside',
           marker_color='#4ECDC4',
           name='粗利額'),
    row=1, col=2
)

# 3. 商品別粗利額 TOP10
top10_profit = df_product.nlargest(10, 'gross_profit')
fig.add_trace(
    go.Bar(y=top10_profit['product_name'], x=top10_profit['gross_profit'],
           text=top10_profit['gross_profit'].apply(lambda x: f'¥{x:,.0f}'),
           textposition='outside',
           orientation='h',
           marker_color='#95E1D3',
           name='粗利額'),
    row=2, col=1
)

# 4. 商品別粗利率 TOP10
top10_margin = df_product.nlargest(10, 'gross_margin_pct')
fig.add_trace(
    go.Bar(y=top10_margin['product_name'], x=top10_margin['gross_margin_pct'],
           text=top10_margin['gross_margin_pct'].apply(lambda x: f'{x:.1f}%'),
           textposition='outside',
           orientation='h',
           marker_color='#F38181',
           name='粗利率'),
    row=2, col=2
)

# レイアウト調整
fig.update_xaxes(title_text='リージョン', row=1, col=1)
fig.update_yaxes(title_text='達成率 (%)', row=1, col=1)
fig.update_xaxes(title_text='カテゴリ', row=1, col=2)
fig.update_yaxes(title_text='粗利額 (円)', row=1, col=2)
fig.update_xaxes(title_text='粗利額 (円)', row=2, col=1)
fig.update_xaxes(title_text='粗利率 (%)', row=2, col=2)

fig.update_layout(
    height=900,
    title_text='2025年3月 総合分析ダッシュボード',
    showlegend=False
)

fig.show()

# COMMAND ----------

# MAGIC %md
# MAGIC ### シナリオ 5: 複合的な分析(複数関数の連携)
# MAGIC
# MAGIC 一つの質問に対して、アシスタントが複数の関数を自律的に組み合わせるシーンです。
# MAGIC
# MAGIC **プロンプト例:**
# MAGIC > 2025年3月のKPIと目標達成率を確認して、目標未達のリージョンについて
# MAGIC > そのリージョンの商品別利益も教えてください。
# MAGIC
# MAGIC **期待される動作:**
# MAGIC 1. `monthly_kpi('2025-03')` で全体のKPIを取得
# MAGIC 2. `target_achievement('2025-03')` で未達リージョンを特定
# MAGIC 3. 未達リージョンに対して `net_sales` や `product_profitability` で深掘り
# MAGIC 4. 結果を統合して分析コメントを生成

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4: 発展的な使い方
# MAGIC
# MAGIC ### MCP結果 → コード生成
# MAGIC
# MAGIC MCPツールの結果をもとに、可視化コードの生成を依頼できます。
# MAGIC
# MAGIC > リージョン別売上の結果を棒グラフで可視化するPythonコードを書いてください。
# MAGIC
# MAGIC ### MCP結果 → 次のアクション提案
# MAGIC
# MAGIC > 返品率が高いですが、返品が多い商品と返品理由を調べるにはどうすればいいですか?

# COMMAND ----------

# DBTITLE 1,リージョン別売上データの準備
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

# 2025年第1四半期のリージョン別売上データ
region_sales_data = {
    'region': ['札幌', '大阪', '名古屋', '福岡', '東京'],
    'net_sales_amount': [4467123, 4092284, 3523932, 3276550, 2874660],
    'valid_order_count': [39, 40, 44, 36, 46]
}

df_region_sales = pd.DataFrame(region_sales_data)
df_region_sales = df_region_sales.sort_values('net_sales_amount', ascending=False)

display(df_region_sales)

# COMMAND ----------

# DBTITLE 1,リージョン別売上の棒グラフ
# リージョン別売上を棒グラフで可視化
fig = px.bar(
    df_region_sales,
    x='region',
    y='net_sales_amount',
    title='2025年第1四半期 リージョン別正味売上',
    labels={'net_sales_amount': '正味売上 (円)', 'region': 'リージョン'},
    text='net_sales_amount',
    color='net_sales_amount',
    color_continuous_scale='Blues'
)

fig.update_traces(
    texttemplate='¥%{text:,.0f}',
    textposition='outside'
)

fig.update_layout(
    height=500,
    showlegend=False,
    yaxis_title='正味売上 (円)',
    xaxis_title='リージョン'
)

fig.show()

# COMMAND ----------

# DBTITLE 1,注文件数との比較グラフ
# 売上と注文件数を並べて比較
fig2 = go.Figure()

# 売上の棒グラフ(左軸)
fig2.add_trace(
    go.Bar(
        x=df_region_sales['region'],
        y=df_region_sales['net_sales_amount'],
        name='正味売上',
        text=df_region_sales['net_sales_amount'].apply(lambda x: f'¥{x:,.0f}'),
        textposition='outside',
        marker_color='#4ECDC4',
        yaxis='y'
    )
)

# 注文件数の折れ線グラフ(右軸)
fig2.add_trace(
    go.Scatter(
        x=df_region_sales['region'],
        y=df_region_sales['valid_order_count'],
        name='有効注文数',
        text=df_region_sales['valid_order_count'],
        textposition='top center',
        mode='lines+markers+text',
        marker=dict(size=10, color='#FF6B6B'),
        line=dict(width=3, color='#FF6B6B'),
        yaxis='y2'
    )
)

fig2.update_layout(
    title='2025年第1四半期 リージョン別売上と注文件数',
    xaxis=dict(title='リージョン'),
    yaxis=dict(
        title='正味売上 (円)',
        side='left'
    ),
    yaxis2=dict(
        title='有効注文数',
        side='right',
        overlaying='y'
    ),
    height=500,
    legend=dict(x=0.01, y=0.99)
)

fig2.show()

# COMMAND ----------

# MAGIC %md
# MAGIC ## 返品分析に必要な追加UC関数の例
# MAGIC
# MAGIC ### 1. 商品別返品率関数
# MAGIC ```sql
# MAGIC CREATE OR REPLACE FUNCTION mcp_demo.return_rate_by_product(
# MAGIC   start_date STRING,
# MAGIC   end_date STRING,
# MAGIC   category_filter STRING
# MAGIC )
# MAGIC RETURNS TABLE(
# MAGIC   product_name STRING,
# MAGIC   category STRING,
# MAGIC   total_orders INT,
# MAGIC   returned_orders INT,
# MAGIC   return_rate DECIMAL(5,2),
# MAGIC   return_amount DECIMAL(15,2)
# MAGIC )
# MAGIC COMMENT '商品別の返品率と返品金額を算出します。'
# MAGIC RETURN
# MAGIC   SELECT 
# MAGIC     product_name,
# MAGIC     category,
# MAGIC     COUNT(*) as total_orders,
# MAGIC     SUM(CASE WHEN order_status = 'returned' THEN 1 ELSE 0 END) as returned_orders,
# MAGIC     ROUND(SUM(CASE WHEN order_status = 'returned' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as return_rate,
# MAGIC     SUM(CASE WHEN order_status = 'returned' THEN final_amount ELSE 0 END) as return_amount
# MAGIC   FROM mcp_demo.orders
# MAGIC   WHERE order_date BETWEEN start_date AND end_date
# MAGIC     AND (category_filter = 'ALL' OR category = category_filter)
# MAGIC   GROUP BY product_name, category
# MAGIC   ORDER BY return_rate DESC;
# MAGIC ```
# MAGIC
# MAGIC ### 2. 返品理由分析関数
# MAGIC ```sql
# MAGIC CREATE OR REPLACE FUNCTION mcp_demo.return_reasons(
# MAGIC   start_date STRING,
# MAGIC   end_date STRING
# MAGIC )
# MAGIC RETURNS TABLE(
# MAGIC   return_reason STRING,
# MAGIC   return_count INT,
# MAGIC   return_amount DECIMAL(15,2),
# MAGIC   avg_days_to_return DECIMAL(5,1)
# MAGIC )
# MAGIC COMMENT '返品理由別の集計を行います。'
# MAGIC RETURN
# MAGIC   SELECT 
# MAGIC     return_reason,
# MAGIC     COUNT(*) as return_count,
# MAGIC     SUM(final_amount) as return_amount,
# MAGIC     AVG(DATEDIFF(return_date, order_date)) as avg_days_to_return
# MAGIC   FROM mcp_demo.orders
# MAGIC   WHERE order_status = 'returned'
# MAGIC     AND order_date BETWEEN start_date AND end_date
# MAGIC   GROUP BY return_reason
# MAGIC   ORDER BY return_count DESC;
# MAGIC ```
# MAGIC
# MAGIC ### 3. リージョン×商品別返品分析関数
# MAGIC ```sql
# MAGIC CREATE OR REPLACE FUNCTION mcp_demo.return_analysis_by_region(
# MAGIC   year_month STRING
# MAGIC )
# MAGIC RETURNS TABLE(
# MAGIC   region STRING,
# MAGIC   product_name STRING,
# MAGIC   return_count INT,
# MAGIC   return_rate DECIMAL(5,2),
# MAGIC   top_return_reason STRING
# MAGIC )
# MAGIC COMMENT 'リージョンと商品別の返品状況を分析します。'
# MAGIC ```

# COMMAND ----------

# DBTITLE 1,現在のデータで可能な返品分析の例
# 現在のMCP関数を使った間接的な返品分析アプローチ
import pandas as pd
import plotly.express as px

# 仮説: 返品が多い商品は粗利率が異常に低い、または売上が期待より低い可能性
print("=== 返品分析のための間接的アプローチ ===")
print("\n1. 粗利率が低い商品(返品による損失の可能性)")
low_margin = df_product[df_product['gross_margin_pct'] < 40].sort_values('gross_margin_pct')
display(low_margin[['product_name', 'category', 'revenue', 'gross_margin_pct']])

print("\n2. カテゴリ別の収益性比較(返品率が高いカテゴリの特定)")
display(df_category)

print("\n推奨アクション:")
print("- 上記の低粗利率商品について、元データで返品状況を確認")
print("- 飲料カテゴリは粗利率35.6%と低く、返品が多い可能性")
print("- 電子機器は粗利率40%で、高額商品のため返品の影響が大きい")

# COMMAND ----------

# MAGIC %md
# MAGIC ## データチームへの依頼内容
# MAGIC
# MAGIC 返品分析を強化するため、以下のUC関数の作成を依頼してください:
# MAGIC
# MAGIC ### 必要な関数
# MAGIC
# MAGIC 1. **商品別返品率関数** (`return_rate_by_product`)
# MAGIC    - 入力: 期間、カテゴリフィルタ
# MAGIC    - 出力: 商品名、返品件数、返品率、返品金額
# MAGIC
# MAGIC 2. **返品理由分析関数** (`return_reasons`)
# MAGIC    - 入力: 期間
# MAGIC    - 出力: 返品理由、件数、金額、平均返品日数
# MAGIC
# MAGIC 3. **リージョン×商品別返品関数** (`return_analysis_by_region`)
# MAGIC    - 入力: 年月
# MAGIC    - 出力: リージョン、商品、返品率、主要返品理由
# MAGIC
# MAGIC ### データソース要件
# MAGIC
# MAGIC - `orders`テーブルに`order_status`カラム(returned/cancelled/completed)
# MAGIC - `return_reason`カラム(不良品/サイズ違い/イメージ違い等)
# MAGIC - `return_date`カラム
# MAGIC
# MAGIC ### MCP統合
# MAGIC
# MAGIC 関数作成後、MCPサーバーの設定ファイルに追加することで、
# MAGIC アシスタントが自然言語で返品分析を実行できるようになります。

# COMMAND ----------

# MAGIC %md
# MAGIC ## まとめ: なぜUC関数 × MCP なのか
# MAGIC
# MAGIC **ビジネスロジックの統一**: 「売上」「粗利」「KPI」の定義が関数に閉じ込められ、
# MAGIC 誰が使っても同じ結果が出る。
# MAGIC
# MAGIC **セルフサービス分析の実現**: SQLを書けないユーザーでも、自然言語で
# MAGIC 正しいロジックに基づくデータ分析ができる。
# MAGIC
# MAGIC **ガバナンスの確保**: Unity CatalogのACL・リネージ・監査ログにより、
# MAGIC 誰がいつどの関数を実行したかが記録される。
# MAGIC
# MAGIC **運用負荷の軽減**: データチームへの「この数字出して」という依頼が減り、
# MAGIC データチームはロジックの整備・改善に集中できる。

# COMMAND ----------

# MAGIC %md
# MAGIC ## 参考: 作成済みのUC関数一覧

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
# MAGIC ## クリーンアップ
# MAGIC
# MAGIC デモ終了後にリソースを削除する場合は、以下のセルのコメントを外して実行してください。

# COMMAND ----------

# spark.sql(f"DROP SCHEMA IF EXISTS {S} CASCADE")
# print(f"✅ {S} スキーマを削除しました")
