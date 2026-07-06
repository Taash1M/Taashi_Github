# Logistic Regression — Customer Churn Prediction: Pipeline Diagram

```mermaid
flowchart LR
    A[Synthetic Customer Data] --> B[Feature Engineering]
    B --> C[Train/Test Split]
    C --> D[Logistic Regression Model - fit]
    D --> E[Evaluation Metrics - Accuracy, Precision, Recall, ROC-AUC]
    E --> F[Churn Probability Output]
```

## Narrative
Generates synthetic customer usage/billing data, engineers churn-relevant features, splits into train/test sets, fits a logistic regression classifier, and reports classification evaluation metrics including ROC-AUC.
