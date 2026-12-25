Hi, I'm Taashi Manyanga

**Senior Data & AI Engineering Leader | 15+ Years Building Teams & Platforms at Scale**

Seattle, WA | 💼 Engineering Manager @ Fluke Corporation | 🎓 MS, Information Systems — Foster School of Business (2026)

[![LinkedIn](https://img.shields.io/badge/LinkedIn-Connect-blue)](https://linkedin.com/in/taashi-m-74b14a161)
[![Email](https://img.shields.io/badge/Email-taashir%40gmail.com-red)](mailto:taashir@gmail.com)

---

Who I Am

I'm a **data engineering leader** with 15+ years architecting enterprise platforms that process high-volume event streams. My expertise spans **building high-trust engineering teams**, **shipping production systems**, and **balancing technical depth with people leadership**.

**Current Role:** Leading platform transformation at Fluke Corporation, where my team has:
- 🔌 Led cloud-native architecture migrations that materially cut latency and improved reliability
- 🎯 Raised production reliability through automated testing & monitoring frameworks
- 🚀 Shipped production AI solutions (GPT, LangChain, production ML systems)
- 👥 Built and mentored a high-performing, high-retention engineering team

*(Team, throughput, and cost figures for this role are intentionally kept general rather than disclosing employer-specific numbers publicly. Ask me directly for specifics.)*

---

## What I Bring to the Table

### **Leadership & Team Building**
- ✅ Built and scaled engineering teams from 4 → 14 engineers
- ✅ Hired 26+ engineers across career with strong retention
- ✅ Established Centers of Excellence for data architecture & quality
- ✅ Mentor engineers through senior IC and leadership tracks

### **Technical Execution**
- ✅ Architected 5+ platform transformations (Oracle → Cloud, on-prem → Azure/AWS)
- ✅ Built platforms processing high-volume event streams with sub-second latency requirements
- ✅ Hands-on with Python, SQL, Spark, Airflow, dbt, Kafka
- ✅ Deep expertise in Databricks, Snowflake, BigQuery, Azure Synapse

### **Business Impact**
- ✅ Managed platform investments with clear, demonstrated ROI
- ✅ Delivered material processing-time and cost efficiencies through re-architecture
- ✅ Enabled real-time analytics supporting critical business decisions
- ✅ Cross-functional partnership with Product, Engineering, C-suite

---

## Technical Stack

| Category | Tools |
|---|---|
| **Cloud Platforms** | AWS · Azure · GCP (BigQuery) · Multi-cloud architecture |
| **Data Engineering** | Apache Spark · Kafka · Airflow · dbt · Python · SQL · Azure Data Factory |
| **Data Warehouses** | Databricks · Snowflake · BigQuery · Azure Synapse |
| **DevOps & Quality** | CI/CD · GitHub Actions · pytest · Great Expectations · Docker |
| **AI/ML** | GPT APIs · LangChain · MCP · Production ML systems |
| **Leadership** | Team Building · Operational Excellence · Incident Management · Strategic Planning |

---

## Portfolio Index

25 folders. The five below are new or rebuilt in December 2026 and are the best place to start. Each one runs on a laptop, has tests, and reports numbers from a saved run. They are personal projects on synthetic data, not work done for an employer.

### Start here

| Project | The problem | What the saved run shows |
|---|---|---|
| [22: Change data to lakehouse, with provable deletion](./22_cdc_lakehouse_privacy) | Copy a live order database into Iceberg tables, prove that nothing was lost, and remove a customer everywhere when they ask | All 4 tables match the source to the cent after a crash with 14,000 events in flight. An ordinary delete left the customer's data in 2 files. The full erasure left it in none |
| [23: Invoice match agent](./23_invoice_match_agent) | Let an AI agent check supplier invoices without letting it pay the wrong ones | With a decider that approves everything, plain-code controls cut wrong payments from 1,751 to 174. With a careful one, to zero |
| [24: One cloud bill from three](./24_multicloud_cost_observatory) | Show each team what it costs on AWS, Azure and Google Cloud, and flag unusual days | Totals equal the raw bills. 79% of planted incidents found, with 1.9 false alerts a month against 22.1 for a simple day-over-day rule |
| [25: Late parts and customer orders](./25_supply_chain_ontology) | When a shipment is late, find the orders that will really miss their date, and the cheapest fix | Over 240 delays, 743 orders to look at instead of 5,441. An experiment with the objects, links and actions idea from Palantir Foundry, in open source Python |
| [08: Spark tuning lab](./08_spark_optimization) | Make slow Spark queries fast, and measure which advice is worth following | Built-in functions ran 4.1 times faster than a Python function. Salting a skewed join by hand, a common tip, ran 2.8 times slower |

### By the kind of job

- **Data platforms and engineering:** 22, 08, 24, [02: Data quality gate](./02_data_quality_framework), [01: Platform modernization blueprint](./01_platform_modernization_blueprint), [11: Data Factory CI/CD with medallion layers](./11_adf_ci_cd_medallion)
- **AI agents and forward deployed work:** 23, 25, [18: Multi-agent orchestration](./18_multi_agent_orchestration) (the event bus, tools and approval steps are real, the model replies are mocked, 37 tests), [16: Financial analyst agents](./16_Agentic_Financial_Analyst) (simulated prices and news), [Quack-Quack-What](https://github.com/Taash1M/Quack-Quack-What-) (a separate React and TypeScript app that scores AI agent skills)
- **Applied machine learning and responsible AI:** [19: IoT anomaly detection](./19_iot_anomaly_detection) (30 tests), [20: People analytics](./20_people_analytics_nlp) (33 tests), [21: Responsible AI for HR](./21_responsible_ai_hr) (34 tests), [03: AI and ML governance](./03_ai_ml_governance)
- **Engineering leadership:** [10: Case studies](./10_case_studies_portfolio), [17: Platform leadership assets](./17_platform_leadership_assets)

### Earlier sketches

Small examples of a pattern, kept for reference. They illustrate an idea and aren't complete systems.

- [04: Snowflake SQL and dbt models](./04_snowflake_end_to_end)
- [05: Streaming pipeline](./05_netflix_scale_pipeline), simulated in Python with no Kafka. Project 22 runs the real thing
- [06: dbt warehouse models](./06_dbt_warehouse_modeling)
- [07: Airflow DAG](./07_airflow_orchestration)
- [09: Observability notes](./09_observability_monitoring)
- [12: House prices](./12_ml_linear_regression_house_prices), [13: Customer churn](./13_ml_logistic_regression_churn) and [14: Movie review sentiment](./14_ml_sentiment_analysis), three short teaching scripts
- [15: Streaming case studies](./15_Streaming_Big_Data), patterns modeled on well-known companies, with no link to them

---

## By The Numbers

| Metric | Detail |
|---|---|
| 15+ Years | Data Engineering Leadership |
| 26+ Engineers | Hired & Mentored (career total) |
| 5+ Platforms | Architected & Transformed (career total) |
| 251 Tests | In the ten projects that [CI](./.github/workflows/tests.yml) runs on every change. [`tools/check_claims.py`](./tools/check_claims.py) checks the counts in each README |
| 3 Cloud Platforms | AWS, Azure, GCP |

---

## Current Focus

🔥 **Agentic AI Systems** - Multi-agent orchestration, MCP tool integration, autonomous pipelines
🧠 **People Analytics & Responsible AI** - NLP, fairness frameworks, model governance
☁️ **Multi-cloud optimization** - AWS + Azure + GCP patterns
📚 **Machine Learning, AI and Information Systems** - MS, Foster School of Business (2026)

---

## Let's Connect

I'm currently exploring **Director and Senior Manager Data Engineering** opportunities where I can:
- 🏗️ Architect data platforms at enterprise scale
- 👥 Build and mentor high-performing engineering teams
- 🚀 Set technical direction with hands-on leadership
- 📊 Deliver measurable business impact through data systems

### **Contact Information**

📧 **Email:** taashir@gmail.com
💼 **LinkedIn:** [linkedin.com/in/taashi-m-74b14a161](https://linkedin.com/in/taashi-m-74b14a161)
📍 **Location:** Seattle, WA | **Open to:** Remote opportunities
🎓 **Education:** MS Information Systems, Foster School of Business (2026); BSc Economics (Applied Statistics and Econometrics)

---

## What I'm Looking For

### **Ideal Role Characteristics:**
- **Level:** Director or Senior Manager, Data Engineering
- **Team Size:** Managing 10~15+ engineers or multiple teams
- **Focus:** Platform architecture, data infrastructure and modeling, or analytics engineering
- **Culture:** High trust, fast execution, reliable operations, growth mindset
- **Platforms and Technologies:** Tech companies at scale (Snowflake, Azure, AWS, Databricks, etc.)

---

*Projects updated: December 25, 2026*
*Profile Status: ✅ Active - Open to Director/Senior Manager opportunities*

---

**🌟 If you've made it this far, let's connect! I'd love to discuss data engineering at scale, team building, or opportunities to collaborate.**
