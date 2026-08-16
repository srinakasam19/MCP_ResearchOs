# Project Orion Architecture

> [!IMPORTANT]
> Project Orion is our next-generation internal data processing pipeline designed to handle over 10 petabytes of telemetry data per day. It completely replaces the legacy "Project Apollo" system.

## Core Components

| Component | Technology | Description |
| :--- | :--- | :--- |
| **Orion Ingestion Gateway** | Rust & gRPC | Handles authentication and initial validation of incoming telemetry events from millions of IoT devices. |
| **The Event Bus** | Apache Kafka | The central nervous system. Topics are partitioned by region (`us-east`, `us-west`, `eu-central`, `ap-south`). |
| **Stream Processing (The "Crucible")** | Apache Flink | Real-time anomaly detection using our proprietary `Anomaly-X` machine learning model. |
| **Cold Storage** | AWS S3 & Iceberg | All raw data is flushed to AWS S3 using Iceberg table formats for later querying via Amazon Athena. |

## Timeline

> [!NOTE]
> All phases are currently on track for their targeted completion dates.

- **Phase 1 (Ingestion)**: Targeted completion by Q3 2026.
- **Phase 2 (Crucible ML)**: Targeted completion by Q1 2027.
- **Phase 3 (Apollo Deprecation)**: Targeted for Q4 2027.

## Key Contacts

For questions or to request architecture reviews, please reach out to the project leads:

- **Lead Architect**: Sarah Jenkins (sjenkins@company.internal)
- **Data Engineering Lead**: Marcus Wei (mwei@company.internal)
- **Security Reviewer**: Alex Rivera (arivera@company.internal)
