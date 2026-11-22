from dataclasses import dataclass

from app.schemas.job import JobCategory


@dataclass(frozen=True)
class Role:
    title: str
    required: tuple[str, ...]
    preferred: tuple[str, ...]
    duties: tuple[str, str, str]


ROLES: dict[JobCategory, tuple[Role, ...]] = {
    "ai-ml": (
        Role(
            "Machine Learning Engineer", ("Python", "PyTorch", "SQL", "scikit-learn"),
            ("MLflow", "Docker", "Feast"),
            (
                "Build training pipelines and compare new models against simple, reproducible baselines.",
                "Investigate drift in feature distributions and define when a model needs retraining.",
                "Track calibration and error rates across cohorts before promoting a model.",
            ),
        ),
        Role(
            "Applied NLP Engineer", ("Python", "Transformers", "PyTorch", "spaCy"),
            ("ONNX", "FastAPI", "MLflow"),
            (
                "Train text classifiers and extraction models on noisy operational documents.",
                "Design annotation guidelines and audit examples where reviewers disagree.",
                "Optimize tokenization and batch inference while tracking quality on long inputs.",
            ),
        ),
        Role(
            "Computer Vision Engineer", ("Python", "OpenCV", "PyTorch", "NumPy"),
            ("ONNX", "TensorRT", "C++"),
            (
                "Develop object detection models for cameras operating under variable lighting.",
                "Slice evaluation results by camera and capture conditions to find brittle behavior.",
                "Measure the effect of quantization on throughput and detection accuracy.",
            ),
        ),
        Role(
            "MLOps Engineer", ("Python", "Docker", "Kubernetes", "MLflow"),
            ("Prometheus", "Terraform", "GitHub Actions"),
            (
                "Automate model promotion with approval gates and a tested rollback path.",
                "Add metrics for inference latency and failed predictions to the on-call dashboard.",
                "Pin model artifacts and feature snapshots so release evaluations can be replayed.",
            ),
        ),
        Role(
            "AI Evaluation Engineer", ("Python", "pytest", "SQL", "Pandas"),
            ("Hugging Face", "FastAPI", "DuckDB"),
            (
                "Build evaluation suites that catch regressions on underspecified user inputs.",
                "Work with reviewers to turn disagreement cases into repeatable acceptance tests.",
                "Report quality and cost together so feature owners can compare candidate releases.",
            ),
        ),
    ),
    "python-backend": (
        Role(
            "Python API Engineer", ("Python", "FastAPI", "PostgreSQL", "pytest"),
            ("Docker", "Redis", "OpenTelemetry"),
            (
                "Design versioned REST endpoints and write integration tests for authorization and validation.",
                "Profile database-backed requests and remove redundant queries from the request path.",
                "Document API compatibility rules and review migration plans with client teams.",
            ),
        ),
        Role(
            "Django Backend Developer", ("Python", "Django", "PostgreSQL", "Celery"),
            ("Redis", "pytest", "Sentry"),
            (
                "Move long-running workflows into retryable background jobs with clear status reporting.",
                "Improve slow admin screens by inspecting query plans and adding appropriate indexes.",
                "Build audit trails for support staff who need to reconstruct state changes.",
            ),
        ),
        Role(
            "Python Integration Engineer", ("Python", "HTTP", "Pydantic", "SQL"),
            ("RabbitMQ", "OpenAPI", "pytest"),
            (
                "Implement partner connectors with contract tests for version and schema changes.",
                "Define backoff and idempotency for webhook retries and duplicate deliveries.",
                "Build reconciliation commands for events that fail after crossing service boundaries.",
            ),
        ),
        Role(
            "Python Platform Engineer", ("Python", "Linux", "Docker", "Git"),
            ("Terraform", "GitHub Actions", "Prometheus"),
            (
                "Create Python packaging and release templates that teams can adopt incrementally.",
                "Improve local test environments so developers can reproduce CI failures quickly.",
                "Add diagnostics for runtime dependency and configuration mismatches.",
            ),
        ),
        Role(
            "Backend Reliability Engineer", ("Python", "PostgreSQL", "Redis", "pytest"),
            ("OpenTelemetry", "Grafana", "Kubernetes"),
            (
                "Trace intermittent request failures through service and database logs.",
                "Test circuit breakers and timeout budgets under realistic dependency failures.",
                "Replace ad hoc retry logic with explicit policies that protect downstream services.",
            ),
        ),
    ),
    "full-stack": (
        Role(
            "Product Full-Stack Engineer", ("TypeScript", "React", "Node.js", "PostgreSQL"),
            ("Playwright", "Next.js", "OpenAPI"),
            (
                "Ship an account workflow across database, API, and frontend with end-to-end tests.",
                "Review loading, empty, and recovery states with design before rolling out a new feature.",
                "Track slow user journeys and move avoidable client work onto the server.",
            ),
        ),
        Role(
            "Python and React Full-Stack Developer", ("Python", "FastAPI", "React", "SQL"),
            ("TypeScript", "Docker", "Playwright"),
            (
                "Build data-entry screens with predictable validation across client and API.",
                "Create bulk operations with progress reporting and useful error states for operators.",
                "Add contract tests so API response changes do not break existing screens.",
            ),
        ),
        Role(
            "Internal Tools Engineer", ("TypeScript", "React", "PostgreSQL", "REST"),
            ("Docker", "Storybook", "SQLAlchemy"),
            (
                "Replace manual spreadsheet workflows with role-specific operations screens.",
                "Build audit views and export options for teams that review operational decisions.",
                "Gather feedback from operators and streamline the most time-consuming tasks.",
            ),
        ),
        Role(
            "Commerce Full-Stack Developer", ("TypeScript", "Next.js", "Node.js", "SQL"),
            ("Redis", "Playwright", "OpenTelemetry"),
            (
                "Build inventory and checkout features that handle retries without double submission.",
                "Test how pricing changes propagate through storefront and fulfillment views.",
                "Instrument errors in the purchase flow so support can identify recoverable failures.",
            ),
        ),
        Role(
            "Analytics Product Engineer", ("TypeScript", "React", "Python", "SQL"),
            ("D3.js", "FastAPI", "DuckDB"),
            (
                "Build filterable reports backed by parameterized queries and predictable time ranges.",
                "Add accessible summaries alongside charts and handle incomplete data explicitly.",
                "Agree on metric definitions with analysts and test the numbers shown to customers.",
            ),
        ),
    ),
    "data-engineering": (
        Role(
            "Data Pipeline Engineer", ("Python", "SQL", "Apache Airflow", "PostgreSQL"),
            ("dbt", "Great Expectations", "AWS"),
            (
                "Build incremental pipelines with reprocessing support for late upstream data.",
                "Add row-count, freshness, and uniqueness checks to nightly data loads.",
                "Document pipeline dependencies so analysts can trace changes to source systems.",
            ),
        ),
        Role(
            "Streaming Data Engineer", ("Apache Kafka", "Python", "SQL", "Apache Flink"),
            ("Schema Registry", "Prometheus", "Kubernetes"),
            (
                "Build streaming aggregations that handle event time and out-of-order data.",
                "Define compatibility checks for producers that change event schemas.",
                "Measure consumer lag and investigate partition imbalance under peak load.",
            ),
        ),
        Role(
            "Analytics Engineer", ("SQL", "dbt", "Python", "Git"),
            ("BigQuery", "Snowflake", "Looker"),
            (
                "Translate business rules into tested transformation models with documented grain.",
                "Reconcile published metrics against source data during reporting changes.",
                "Review slow warehouse queries and improve incremental materialization.",
            ),
        ),
        Role(
            "Lakehouse Engineer", ("Python", "Apache Spark", "SQL", "Parquet"),
            ("Apache Iceberg", "Trino", "AWS"),
            (
                "Build repeatable partition maintenance and compaction workflows for large tables.",
                "Measure the impact of schema evolution on older data consumers.",
                "Investigate small-file overhead and tune ingestion batch sizes.",
            ),
        ),
        Role(
            "Data Quality Engineer", ("Python", "SQL", "pytest", "Great Expectations"),
            ("dbt", "Apache Airflow", "DuckDB"),
            (
                "Test business invariants before new datasets are released to downstream teams.",
                "Define alert thresholds for anomalous volumes and missing source extracts.",
                "Create reproducible incident queries to explain data-quality failures.",
            ),
        ),
    ),
    "devops-cloud": (
        Role(
            "Cloud Infrastructure Engineer", ("Terraform", "AWS", "Linux", "Git"),
            ("AWS IAM", "Python", "Terratest"),
            (
                "Maintain infrastructure modules for sandbox and shared service environments.",
                "Review changes to network boundaries and permissions before deployment.",
                "Exercise infrastructure recovery procedures and document state ownership.",
            ),
        ),
        Role(
            "Kubernetes Platform Engineer", ("Kubernetes", "Helm", "Docker", "Linux"),
            ("Argo CD", "Prometheus", "Go"),
            (
                "Improve cluster deployment templates with health, resource, and rollout defaults.",
                "Investigate scheduling and capacity failures with application teams.",
                "Test upgrade procedures in staging and document how to recover a failed rollout.",
            ),
        ),
        Role(
            "Site Reliability Engineer", ("Linux", "Python", "Prometheus", "Grafana"),
            ("Kubernetes", "OpenTelemetry", "Terraform"),
            (
                "Define service-level objectives and tune alerts around user-visible errors.",
                "Run incident reviews and turn recurring failure modes into runbook improvements.",
                "Measure recovery time during controlled service and network disruptions.",
            ),
        ),
        Role(
            "Build and Release Engineer", ("GitHub Actions", "Docker", "Bash", "Git"),
            ("Python", "Artifact Registry", "Terraform"),
            (
                "Reduce CI time by fixing caching and splitting unrelated test workloads.",
                "Publish reproducible release artifacts with versioned metadata.",
                "Develop rollback workflows and test them before production release windows.",
            ),
        ),
        Role(
            "Cloud Operations Engineer", ("GCP", "Linux", "Terraform", "Bash"),
            ("Kubernetes", "Grafana", "Python"),
            (
                "Investigate resource saturation and coordinate resizing with service owners.",
                "Review cloud usage reports and identify idle services with attributable costs.",
                "Automate routine maintenance while keeping human approval for risky changes.",
            ),
        ),
    ),
    "frontend": (
        Role(
            "Frontend React Engineer", ("React", "TypeScript", "CSS", "HTML"),
            ("Playwright", "Storybook", "TanStack Query"),
            (
                "Build accessible forms and list views backed by paginated API data.",
                "Optimize render paths and measure interaction latency on lower-end devices.",
                "Improve keyboard navigation and test focus restoration after dialogs close.",
            ),
        ),
        Role(
            "Design Systems Developer", ("React", "TypeScript", "CSS", "Storybook"),
            ("Figma", "Playwright", "WCAG"),
            (
                "Implement primitives for layouts and form controls with consistent state behavior.",
                "Extend visual regression coverage for theme and density variants.",
                "Help product teams migrate from inconsistent one-off components.",
            ),
        ),
        Role(
            "Next.js Frontend Developer", ("Next.js", "React", "TypeScript", "CSS"),
            ("Web Vitals", "Playwright", "Tailwind CSS"),
            (
                "Build data-backed pages with clear server rendering and client hydration boundaries.",
                "Reduce duplicate data requests during page transitions on slow networks.",
                "Measure page speed and prioritize fixes that improve the most visited views.",
            ),
        ),
        Role(
            "Data Visualization Frontend Engineer", ("D3.js", "TypeScript", "SVG", "React"),
            ("Canvas", "Web Accessibility", "Playwright"),
            (
                "Build interactive charts that preserve readable labels at dashboard sizes.",
                "Handle dense series with appropriate aggregation and accessible tabular alternatives.",
                "Test chart behavior for missing values, date boundaries, and keyboard users.",
            ),
        ),
        Role(
            "Web Accessibility Engineer", ("HTML", "CSS", "JavaScript", "WCAG"),
            ("ARIA", "Playwright", "React"),
            (
                "Audit key journeys with screen readers and document reproducible findings.",
                "Fix invalid focus order and missing context on dynamically updated controls.",
                "Add accessibility checks to CI and distinguish manual review from automated coverage.",
            ),
        ),
    ),
    "software-internships": (
        Role(
            "Software Engineering Intern", ("Python", "Git", "SQL"),
            ("FastAPI", "pytest", "Docker"),
            (
                "Deliver a small API feature and add tests for invalid and successful requests.",
                "Pair with a mentor to investigate a bug and document how to reproduce it.",
                "Review existing scripts and automate a repetitive development task.",
            ),
        ),
        Role(
            "Backend Engineering Intern", ("Python", "HTTP", "Git"),
            ("PostgreSQL", "FastAPI", "pytest"),
            (
                "Implement an internal endpoint and review its response schema with an engineer.",
                "Add regression tests for unexpected values returned from the database.",
                "Write a short runbook for running and debugging a service locally.",
            ),
        ),
        Role(
            "Software Test Engineering Intern", ("Python", "pytest", "Git"),
            ("Playwright", "HTTP", "GitHub Actions"),
            (
                "Add automated tests for an onboarding workflow and its common failure states.",
                "Reduce flaky checks by replacing unbounded sleeps with observable conditions.",
                "Group recurring CI failures and present a short plan for reducing them.",
            ),
        ),
        Role(
            "Developer Tools Intern", ("Python", "Git", "Bash"),
            ("Docker", "GitHub Actions", "Linux"),
            (
                "Improve local setup by validating common configuration errors early.",
                "Pair with maintainers to add tests for a small command-line tool.",
                "Measure a slow development workflow and propose a focused improvement.",
            ),
        ),
        Role(
            "Web Engineering Intern", ("JavaScript", "HTML", "CSS", "Git"),
            ("React", "TypeScript", "Playwright"),
            (
                "Implement a responsive page and review its states with a designer.",
                "Test navigation and validation with keyboard-only input.",
                "Document visual changes and incorporate feedback from a code review.",
            ),
        ),
    ),
    "other": (
        Role(
            "Supply Chain Coordinator", ("Excel", "Inventory Planning", "Vendor Communication"),
            ("ERP", "Forecasting", "Purchase Orders"),
            (
                "Reconcile inventory discrepancies with warehouse and purchasing teams.",
                "Track inbound orders and communicate changes in supplier delivery dates.",
                "Summarize stockout patterns and flag products that need replenishment.",
            ),
        ),
        Role(
            "B2B Account Manager", ("CRM", "Account Management", "Negotiation"),
            ("Customer Success", "Sales Forecasting", "Presentations"),
            (
                "Maintain an account plan and coordinate quarterly reviews with customers.",
                "Track renewal risks and follow up on unresolved customer issues.",
                "Prepare proposals and coordinate internal approvals for contract changes.",
            ),
        ),
        Role(
            "Content Marketing Specialist", ("Copywriting", "SEO", "Content Strategy"),
            ("Web Analytics", "Email Marketing", "CMS"),
            (
                "Build an editorial calendar from customer interviews and campaign priorities.",
                "Write and edit case studies with substantive review from subject-matter experts.",
                "Compare engagement by distribution channel and refine upcoming topics.",
            ),
        ),
        Role(
            "Finance Operations Analyst", ("Excel", "Reconciliation", "Financial Reporting"),
            ("ERP", "Accounts Payable", "Budgeting"),
            (
                "Reconcile invoice records and follow up on missing approvals.",
                "Prepare variance explanations during month-end close.",
                "Document recurring accounting exceptions and coordinate their resolution.",
            ),
        ),
        Role(
            "Facilities Operations Coordinator", ("Scheduling", "Vendor Management", "Work Orders"),
            ("Budgeting", "Occupational Safety", "Excel"),
            (
                "Schedule preventive maintenance and confirm work with service vendors.",
                "Track open facilities requests and communicate timing to affected teams.",
                "Review service invoices against completed work orders and escalate discrepancies.",
            ),
        ),
    ),
}
