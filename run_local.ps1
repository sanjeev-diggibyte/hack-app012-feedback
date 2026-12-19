# Run the app on this computer with your own Databricks access, then open http://localhost:8501
# First time, or after the sign-in expires: databricks auth login --host https://diggibyte.databricks.com --profile app012
Set-Location $PSScriptRoot
$env:DATABRICKS_CONFIG_PROFILE = "app012"
$env:DATABRICKS_HOST = "https://dbc-a1adf718-02a7.cloud.databricks.com"
$env:DASHBOARD_URL = "https://diggibyte.databricks.com/dashboardsv3/01f1fb6f31b2182fb6868cdf300c7693/published?o=7474644116043573"
uv run --no-project --python 3.11 --with-requirements requirements.txt streamlit run app.py --server.address localhost --server.headless true
