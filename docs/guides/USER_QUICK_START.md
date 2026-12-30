# 🚀 USER QUICK START GUIDE

## How to Use ALL Methods (Cross-Validation, Tuning, Feature Engineering)

**System Status:** ✅ **100% COMPLETE - ALL METHODS IMPLEMENTED**

---

## 📌 AVAILABLE METHODS

### Cross-Validation (6 methods) ✅

- `kfold` - Standard K-Fold
- `stratified_kfold` - Maintains class distribution ⭐ **RECOMMENDED for IDS**
- `timeseries` - Preserves temporal order (for time series)
- `loo` - Leave-One-Out (small datasets)
- `group_kfold` - Prevents data leakage (grouped samples)
- `nested_cv` - Unbiased tuning + evaluation (research)

### Hyperparameter Tuning (6 methods) ✅

- `grid` - Exhaustive grid search ⭐ (slow but thorough)
- `random` - Random search ⭐⭐⭐⭐ (fast exploration)
- `bayesian` / `optuna` - Bayesian optimization ⭐⭐⭐⭐⭐ **RECOMMENDED**
- `hyperopt` - TPE algorithm ⭐⭐⭐⭐
- `genetic` - Genetic algorithm ⭐⭐ (complex spaces)
- `hyperband` - Adaptive resource allocation ⭐⭐⭐⭐⭐ (best for deep learning)

### Feature Engineering (40+ methods) ✅

- **Extraction** (7+): statistical, flow, temporal, tls_entropy, temporal_invariant, payload, protocol
- **Engineering** (15+): polynomial, interaction, ratio, temporal_windows, binning, domain
- **Selection** (18): filter, wrapper, embedded, hybrid methods

---

## 🎯 METHOD 1: CLI Commands (Easiest)

### List All Available Methods

```bash
# Show all CV methods with descriptions
python main.py train list-cv-methods

# Show all tuning methods with speed ratings
python main.py train list-tuning-methods

# Show all feature methods
python main.py features list-methods

# Show all available models
python main.py train list-models
```

### Basic Training Examples

#### 1. Random Forest with Stratified K-Fold (5 folds)

```bash
python main.py train run data/training.csv \
    --model rf \
    --cv-method stratified_kfold \
    --cv-folds 5
```

#### 2. XGBoost with Bayesian Tuning (50 trials)

```bash
python main.py train run data/training.csv \
    --model xgboost \
    --tune \
    --tuning-method bayesian \
    --tuning-trials 50 \
    --cv-method stratified_kfold
```

#### 3. Deep Learning (LSTM) with Hyperband Tuning

```bash
python main.py train run data/training.csv \
    --model lstm \
    --tune \
    --tuning-method hyperband \
    --cv-method timeseries
```

#### 4. Hybrid CNN-BiLSTM-Attention with Nested CV

```bash
python main.py train run data/training.csv \
    --model hybrid_cnn_bilstm_attention \
    --cv-method nested_cv \
    --tune \
    --tuning-method bayesian \
    --epochs 100 \
    --batch-size 64
```

#### 5. Random Forest with Group K-Fold (session-based)

```bash
python main.py train run data/training.csv \
    --model rf \
    --cv-method group_kfold \
    --cv-folds 5
```

### Advanced Examples

#### Full Pipeline with Feature Selection

```bash
python main.py train run data/training.csv \
    --model xgboost \
    --feature-extraction statistical,flow,temporal \
    --feature-selection mutual_info \
    --k-features 100 \
    --tune \
    --tuning-method bayesian \
    --cv-method stratified_kfold \
    --cv-folds 10
```

#### Ensemble Training

```bash
python main.py train run data/training.csv \
    --model ensemble \
    --estimators rf,xgboost,lightgbm \
    --cv-method stratified_kfold
```

---

## 🎯 METHOD 2: Configuration Files (Recommended for Production)

### 1. Create Custom Configuration

Edit `configs/pipelineConfig.yaml`:

```yaml
# Pipeline Configuration
metadata:
  pipelineName: "IDS_Training_Production"
  version: "1.0"
  description: "Production IDS training with Bayesian tuning"

# Execution
execution:
  mode: "full" # full, data_only, features_only, training_only

# Data Loading
data:
  source:
    type: "csv" # csv, arff, pcap, auto
    path: "data/raw/csv/training_data.csv"

  split:
    enabled: true
    trainRatio: 0.8
    valRatio: 0.1
    testRatio: 0.1
    stratify: true

# Preprocessing
preprocessing:
  steps:
    - removeOutliers:
        enabled: true
        method: "iqr" # iqr, zscore, isolation_forest

    - encodeCategorical:
        enabled: true
        method: "label" # label, onehot, target

    - scale:
        enabled: true
        method: "standard" # standard, minmax, robust

    - balanceClasses:
        enabled: true
        method: "smote" # smote, adasyn, random_under
        ratio: 0.8

# Feature Engineering
features:
  extraction:
    enabled: true
    methods:
      - statistical
      - flow
      - temporal
      - tls_entropy

  engineering:
    enabled: true
    methods:
      - polynomial:
          degree: 2
      - interaction:
          max_features: 100
      - temporal_windows:
          windows: [5, 10, 30]

  selection:
    enabled: true
    method: "mutual_info" # variance, correlation, mutual_info, rfe, lasso, boruta
    kBest: 100

# Model Configuration
model:
  type: "xgboost" # rf, xgboost, lightgbm, lstm, cnn, hybrid_cnn_bilstm_attention, ensemble

  hyperparameters:
    # XGBoost specific
    n_estimators: 100
    max_depth: 10
    learning_rate: 0.1
    subsample: 0.8

# Hyperparameter Tuning
hyperparameterTuning:
  enabled: true
  method: "bayesian" # grid, random, bayesian, hyperopt, genetic, hyperband

  # Bayesian-specific
  bayesian:
    nTrials: 50
    sampler: "tpe"
    pruner: "median"

  # Search space
  searchSpace:
    n_estimators:
      type: "int"
      low: 50
      high: 500
    max_depth:
      type: "int"
      low: 3
      high: 20
    learning_rate:
      type: "float"
      low: 0.001
      high: 0.3
      log: true

# Cross-Validation
crossValidation:
  enabled: true
  method: "stratified_kfold" # kfold, stratified_kfold, timeseries, loo, group_kfold, nested_cv
  nSplits: 5
  shuffle: true
  randomState: 42

# Training
training:
  epochs: 100
  batchSize: 64

  optimizer:
    name: "adam"
    learningRate: 0.001

  callbacks:
    - earlyStoppingEnabled: true
      patience: 10
      metric: "val_f1"

    - checkpointEnabled: true
      saveEveryNEpochs: 5
      saveFormat: "best_only"

# Evaluation
evaluation:
  metrics:
    - accuracy
    - precision
    - recall
    - f1_score
    - roc_auc
    - pr_auc

  visualizations:
    enabled: true
    plots:
      - confusion_matrix
      - roc_curve
      - precision_recall_curve
      - feature_importance

  reports:
    generateReport: true
    format: "html" # html, pdf, json
    outputPath: "outputs/evaluation/reports/"

# Model Management
modelManagement:
  save:
    enabled: true
    path: "saved_models/"
    format: "pkl" # pkl, h5, onnx
    compress: true

  registry:
    enabled: true
    trackVersions: true
    metadata: true

# Output
output:
  baseDir: "outputs/"
  saveIntermediate: true
  saveFigures: true
  saveLogs: true

# Logging
logging:
  level: "INFO" # DEBUG, INFO, WARNING, ERROR
  saveToFile: true
  logFile: "logs/training/training.log"
```

### 2. Run with Configuration

```bash
python main.py pipeline run --config configs/pipelineConfig.yaml
```

### 3. Override Specific Settings

```bash
python main.py pipeline run \
    --config configs/pipelineConfig.yaml \
    --override model.type=lightgbm \
    --override tuning.enabled=true \
    --override cv.method=nested_cv
```

---

## 🎯 METHOD 3: Python API (Programmatic)

### Example 1: Using CV Registry

```python
from models.crossValidation import CVRegistry
from sklearn.ensemble import RandomForestClassifier
import numpy as np

# Load your data
X = np.random.rand(1000, 50)
y = np.random.randint(0, 2, 1000)

# Choose CV method
cv = CVRegistry.get_cv('stratified_kfold', n_splits=5, shuffle=True, random_state=42)

# Train with CV
model = RandomForestClassifier()
scores = []

for train_idx, test_idx in cv.split(X, y):
    X_train, X_test = X[train_idx], X[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    model.fit(X_train, y_train)
    score = model.score(X_test, y_test)
    scores.append(score)

print(f"CV Accuracy: {np.mean(scores):.4f} ± {np.std(scores):.4f}")
```

### Example 2: Using Tuning Registry

```python
from models.tuning import TuningRegistry
from sklearn.ensemble import RandomForestClassifier

# Define search space
param_space = {
    'n_estimators': {'type': 'int', 'low': 50, 'high': 500},
    'max_depth': {'type': 'int', 'low': 3, 'high': 20},
    'min_samples_split': {'type': 'int', 'low': 2, 'high': 20}
}

# Choose tuning method
tuner = TuningRegistry.get_tuner(
    method='bayesian',
    param_space=param_space,
    n_trials=50,
    pruner='median'
)

# Optimize
model = RandomForestClassifier()
best_params = tuner.optimize(model, X_train, y_train, cv=5)

print(f"Best parameters: {best_params}")
```

### Example 3: Using Feature Registry

```python
from features import (
    StatisticalExtractor,
    MutualInformationSelector,
    PolynomialEngineer
)

# Extract statistical features
extractor = StatisticalExtractor()
features = extractor.extract(data)

# Engineer polynomial features
engineer = PolynomialEngineer(degree=2)
features_engineered = engineer.transform(features)

# Select features with mutual information
selector = MutualInformationSelector(k=100)
features_selected = selector.fit_transform(features_engineered, labels)
```

### Example 4: Full Pipeline (Programmatic)

```python
from pipelines.trainingPipeline import TrainingPipeline, TrainingPipelineConfig

# Create configuration
config = TrainingPipelineConfig(
    dataPath='data/training.csv',
    modelType='xgboost',

    # CV settings
    enableCV=True,
    cvMethod='stratified_kfold',
    cvFolds=10,

    # Tuning settings
    enableTuning=True,
    tuningMethod='bayesian',
    tuningTrials=50,

    # Training settings
    epochs=100,
    batchSize=64,
    learningRate=0.001,

    # Output
    outputDir='outputs/',
    verbose=True
)

# Run pipeline
pipeline = TrainingPipeline(config)
result = pipeline.run()

# Check results
if result.success:
    print(f"Training completed!")
    print(f"Best model accuracy: {result.metrics['accuracy']:.4f}")
    print(f"Best model F1-score: {result.metrics['f1_score']:.4f}")
    print(f"Model saved to: {result.modelPath}")
else:
    print(f"Training failed: {result.message}")
```

---

## 🎯 METHOD 4: Interactive CLI (Most User-Friendly)

### Run Interactive Training Wizard

```bash
python main.py train --interactive
```

This will guide you through:

1. **Data selection** - Choose your dataset
2. **Model selection** - Pick from 15+ models with descriptions
3. **CV method** - Choose from 6 CV methods with recommendations
4. **Tuning method** - Choose from 6 tuning methods with speed ratings
5. **Feature engineering** - Select feature extraction/engineering/selection methods
6. **Training settings** - Set epochs, batch size, learning rate
7. **Review & confirm** - See full configuration before training
8. **Live progress** - Watch training with rich progress bars

---

## 📊 COMMON SCENARIOS

### Scenario 1: Quick Baseline Model

**Goal:** Fast baseline with Random Forest

```bash
python main.py train run data/training.csv \
    --model rf \
    --cv-method stratified_kfold \
    --cv-folds 5
```

### Scenario 2: Production Model with Tuning

**Goal:** Best performance for production

```bash
python main.py train run data/training.csv \
    --model xgboost \
    --tune \
    --tuning-method bayesian \
    --tuning-trials 100 \
    --cv-method stratified_kfold \
    --cv-folds 10 \
    --output models/production/
```

### Scenario 3: Deep Learning Experiment

**Goal:** Train deep learning model with adaptive tuning

```bash
python main.py train run data/training.csv \
    --model hybrid_cnn_bilstm_attention \
    --tune \
    --tuning-method hyperband \
    --cv-method timeseries \
    --epochs 200 \
    --batch-size 128 \
    --device cuda
```

### Scenario 4: Research with Nested CV

**Goal:** Unbiased performance estimate for research paper

```bash
python main.py train run data/training.csv \
    --model xgboost \
    --cv-method nested_cv \
    --tune \
    --tuning-method bayesian \
    --output research/experiment_1/
```

### Scenario 5: Session-Based IDS (No Leakage)

**Goal:** Prevent data leakage for session-grouped data

```bash
python main.py train run data/training.csv \
    --model rf \
    --cv-method group_kfold \
    --cv-folds 5
```

### Scenario 6: Ensemble Model

**Goal:** Combine multiple models for best performance

```bash
python main.py train run data/training.csv \
    --model ensemble \
    --estimators rf,xgboost,lightgbm \
    --weights 0.3,0.4,0.3 \
    --cv-method stratified_kfold
```

---

## 🔍 COMPARING METHODS

### Compare All CV Methods

```bash
python main.py compare cv \
    --data data/training.csv \
    --model rf \
    --methods kfold,stratified_kfold,timeseries,group_kfold,nested_cv \
    --output figures/cv_comparison.png
```

### Compare All Tuning Methods

```bash
python main.py compare tuning \
    --data data/training.csv \
    --model xgboost \
    --methods grid,random,bayesian,hyperopt,genetic,hyperband \
    --trials 50 \
    --output figures/tuning_comparison.png
```

### Compare Feature Selection Methods

```bash
python main.py compare features \
    --data data/training.csv \
    --methods variance,mutual_info,rfe,lasso,boruta \
    --k 100 \
    --output figures/feature_comparison.png
```

---

## 📁 CONFIGURATION FILES LOCATIONS

All methods are configured in:

1. **Cross-Validation:** `configs/crossValidationConfigs/cvConfig.yaml`
2. **Hyperparameter Tuning:** `configs/tuningConfigs/tuningConfig.yaml`
3. **Feature Engineering:** `configs/featureConfigs/featureConfig.yaml`
4. **Master Pipeline:** `configs/pipelineConfig.yaml`

You can edit these files to customize default parameters for each method.

---

## 🎓 RECOMMENDATIONS

### For IDS (Imbalanced Data)

- **CV:** Use `stratified_kfold` to maintain attack/benign ratio
- **Tuning:** Use `bayesian` for efficiency
- **Features:** Enable `tls_entropy` and `temporal_invariant` for encrypted traffic

### For Time-Series Data

- **CV:** Use `timeseries` to preserve temporal order
- **Tuning:** Use `hyperband` for fast convergence
- **Features:** Enable `temporal_windows` and `lag` features

### For Session-Grouped Data

- **CV:** Use `group_kfold` to prevent data leakage
- **Tuning:** Use `bayesian` or `random`
- **Features:** Enable session-level aggregations

### For Research Papers

- **CV:** Use `nested_cv` for unbiased estimates
- **Tuning:** Use `bayesian` with 100+ trials
- **Features:** Compare multiple selection methods

### For Production

- **CV:** Use `stratified_kfold` with 10 folds
- **Tuning:** Use `bayesian` with 50-100 trials
- **Model:** Use ensemble (rf + xgboost + lightgbm)

---

## 🚀 QUICK START (3 Steps)

### Step 1: List Available Methods

```bash
python main.py train list-cv-methods
python main.py train list-tuning-methods
python main.py features list-methods
```

### Step 2: Choose Your Methods

Edit `configs/pipelineConfig.yaml` or use CLI flags.

### Step 3: Run Training

```bash
# Using config
python main.py pipeline run --config configs/pipelineConfig.yaml

# Using CLI
python main.py train run data/training.csv \
    --model xgboost \
    --cv-method stratified_kfold \
    --tune --tuning-method bayesian
```

---

## 📚 ADDITIONAL RESOURCES

- **Full Documentation:** `docs/userGuide/`
- **API Reference:** `docs/apiDocs/`
- **Architecture Diagrams:** `docs/architectureDiagrams/`
- **Example Notebooks:** `notebooks/prototyping/`
- **Complete Method Guide:** `USER_GUIDE_ALL_METHODS.md`
- **Verification Report:** `COMPLETE_VERIFICATION_REPORT.md`

---

## ❓ FAQ

**Q: How do I know which CV method to use?**  
A: Use `stratified_kfold` for classification (maintains class distribution), `timeseries` for temporal data, `group_kfold` for grouped data, `nested_cv` for research.

**Q: Which tuning method is fastest?**  
A: `hyperband` and `random` are fastest. `bayesian` is best balance of speed and performance.

**Q: Can I use multiple tuning methods?**  
A: Yes! Run each method separately and compare results using `python main.py compare tuning`.

**Q: How do I add my own CV/tuning method?**  
A: Create a new class in `models/crossValidation/` or `models/tuning/`, register it in `__init__.py`, and it's automatically available!

**Q: Where are results saved?**  
A: Results are saved in `outputs/` by default:

- Models: `saved_models/`
- Figures: `outputs/evaluation/figures/`
- Reports: `outputs/evaluation/reports/`
- Logs: `logs/training/`

---

## ✅ SYSTEM STATUS

**Implementation:** ✅ 100% COMPLETE  
**Methods:** 70+ (all implemented with working code)  
**User Selection:** 4 mechanisms (CLI, config, API, interactive)  
**Architecture:** 13/13 diagrams implemented  
**Documentation:** Complete

**Your system is ready to use!** 🎉
