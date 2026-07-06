# Sentiment Analysis — Movie Review Classification: Pipeline Diagram

```mermaid
flowchart LR
    A[Movie Review Text Corpus] --> B[Text Preprocessing / Tokenization]
    B --> C[Feature Extraction - TF-IDF / Bag-of-Words]
    C --> D[Train/Test Split]
    D --> E[Classification Model - fit]
    E --> F[Evaluation Metrics - Accuracy, F1]
    F --> G[Sentiment Label Output - Positive/Negative]
```

## Narrative
Preprocesses a corpus of movie reviews, extracts text features, splits into train/test sets, fits a classification model, and reports standard classification evaluation metrics for positive/negative sentiment labeling.
