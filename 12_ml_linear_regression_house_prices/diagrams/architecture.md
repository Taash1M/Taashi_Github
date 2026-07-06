# Linear Regression — Predicting House Prices: Pipeline Diagram

```mermaid
flowchart LR
    A[Synthetic Data Generation] --> B[Feature Matrix Construction]
    B --> C[Train/Test Split]
    C --> D[Linear Regression Model - fit]
    D --> E[Evaluation Metrics - R2, MAE, RMSE]
    E --> F[Prediction Output]
```

## Narrative
Generates a synthetic housing dataset, builds a feature matrix (square footage, bedrooms, location, age, etc.), splits into train/test sets, fits an ordinary least squares linear regression model, and reports standard regression evaluation metrics.
