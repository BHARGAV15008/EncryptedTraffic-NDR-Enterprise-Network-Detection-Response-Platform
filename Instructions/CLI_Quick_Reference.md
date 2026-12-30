# CLI Quick Reference Guide

## 🚀 Main Entry Point

```bash
python main.py [command] [options]
```

---

## 📋 Table of Contents
1. [Data Commands](#data-commands)
2. [Preprocessing Commands](#preprocessing-commands)
3. [Feature Commands](#feature-commands)
4. [Model Commands](#model-commands)
5. [Training Commands](#training-commands)
6. [Tuning Commands](#tuning-commands)
7. [Evaluation Commands](#evaluation-commands)
8. [Inference Commands](#inference-commands)
9. [Pipeline Commands](#pipeline-commands)
10. [Utility Commands](#utility-commands)
11. [Interactive Mode](#interactive-mode)

---

## 1. Data Commands

### Load Data
```bash
# Load CSV file
python main.py data load --type csv --path data/raw/csv/dataset.csv

# Load ARFF file
python main.py data load --type arff --path data/raw/arff/dataset.arff

# Load PCAP file
python main.py data load --type pcap --path data/raw/pcap/traffic.pcap

# Auto-detect file type
python main.py data load --auto-detect --path data/raw/dataset.csv

# Load multiple files
python main.py data load --type csv --path data/raw/csv/*.csv --merge

# Load from directory (batch)
python main.py data load --type csv --dir data/raw/csv/

# Load with configuration file
python main.py data load --config configs/dataConfigs/loaderConfig.yaml
```

### Save Data
```bash
# Save processed data
python main.py data save --output data/processed/cleaned_data.csv --format csv

# Save with compression
python main.py data save --output data/processed/data.parquet --format parquet --compress gzip
```

### Data Info
```bash
# Show dataset information
python main.py data info

# Show detailed statistics
python main.py data info --detailed

# Show schema
python main.py data schema
```

---

## 2. Preprocessing Commands

### Clean Data
```bash
# Remove duplicates and nulls
python main.py preprocess clean --remove-duplicates --handle-nulls drop

# Handle outliers
python main.py preprocess clean --outliers iqr --threshold 1.5

# Complete cleaning pipeline
python main.py preprocess clean --config configs/dataConfigs/preprocessingConfig.yaml
```

### Encode Data
```bash
# Label encoding
python main.py preprocess encode --method label --columns category,type

# One-hot encoding
python main.py preprocess encode --method onehot --columns status

# Target encoding
python main.py preprocess encode --method target --columns location --target label
```

### Normalize/Scale
```bash
# Standard scaling
python main.py preprocess scale --method standard

# Min-Max scaling
python main.py preprocess scale --method minmax --range 0,1

# Robust scaling
python main.py preprocess scale --method robust --columns feature1,feature2
```

### Balance Data
```bash
# SMOTE oversampling
python main.py preprocess balance --method smote --ratio 1.0

# Random undersampling
python main.py preprocess balance --method undersample --ratio 0.5

# Combined approach
python main.py preprocess balance --method combined --oversample smote --undersample random
```

### Handle Missing Values
```bash
# Mean imputation
python main.py preprocess impute --method mean --columns age,income

# KNN imputation
python main.py preprocess impute --method knn --n-neighbors 5

# Iterative imputation
python main.py preprocess impute --method iterative --max-iter 10
```

### Complete Preprocessing Pipeline
```bash
# Run all preprocessing steps
python main.py preprocess run --config configs/dataConfigs/preprocessingConfig.yaml

# Interactive preprocessing
python main.py preprocess interactive

# Save preprocessing pipeline
python main.py preprocess save --output preprocessing_pipeline.pkl
```

---

## 3. Feature Commands

### Feature Engineering
```bash
# Statistical features
python main.py features engineer --method statistical --features mean,std,variance

# Temporal features
python main.py features engineer --method temporal --time-column timestamp

# Network features
python main.py features engineer --method network --domain-specific ids

# Polynomial features
python main.py features engineer --method polynomial --degree 2

# Interaction features
python main.py features engineer --method interaction --pairs auto

# All engineering methods
python main.py features engineer --all --config configs/featureConfigs/engineeringConfig.yaml
```

### Feature Extraction
```bash
# PCA extraction
python main.py features extract --method pca --n-components 50

# LDA extraction
python main.py features extract --method lda --n-components 10

# Kernel PCA
python main.py features extract --method kernel_pca --kernel rbf --n-components 30

# Autoencoder extraction
python main.py features extract --method autoencoder --latent-dim 64 --epochs 100

# t-SNE visualization
python main.py features extract --method tsne --n-components 2 --visualize

# Compare methods
python main.py features extract --compare pca,lda,ica --n-components 50
```

### Feature Selection
```bash
# Filter Methods
python main.py features select --method variance --threshold 0.01
python main.py features select --method correlation --threshold 0.9
python main.py features select --method chi2 --k 100
python main.py features select --method mutual_info --k 100
python main.py features select --method anova --k 100

# Wrapper Methods
python main.py features select --method rfe --n-features 50 --estimator rf
python main.py features select --method rfecv --cv 5 --estimator xgboost
python main.py features select --method sequential --direction forward --n-features 30

# Embedded Methods
python main.py features select --method lasso --alpha 0.01
python main.py features select --method tree --estimator rf --threshold median
python main.py features select --method xgboost --threshold 0.01

# Hybrid Methods
python main.py features select --method boruta --estimator rf --max-iter 100

# Compare selection methods
python main.py features select --compare rfe,lasso,boruta --k 50
```

### Feature Importance
```bash
# Calculate feature importance
python main.py features importance --method permutation --model random_forest

# SHAP importance
python main.py features importance --method shap --model xgboost --visualize

# Plot importance
python main.py features importance --plot --top-n 20
```

### Complete Feature Pipeline
```bash
# Run complete feature pipeline
python main.py features run --config configs/featureConfigs/featureConfig.yaml

# Interactive feature engineering
python main.py features interactive

# Export selected features
python main.py features export --output selected_features.json
```

---

## 4. Model Commands

### List Available Models
```bash
# List all models
python main.py model list

# List by category
python main.py model list --category traditional
python main.py model list --category deep_learning
python main.py model list --category ensemble

# Show model details
python main.py model info --name random_forest
```

### Create Model
```bash
# Create traditional models
python main.py model create --type random_forest --n-estimators 100 --max-depth 10
python main.py model create --type svm --kernel rbf --C 1.0
python main.py model create --type xgboost --learning-rate 0.1 --n-estimators 200

# Create deep learning models
python main.py model create --type cnn --layers 3 --filters 64,128,256
python main.py model create --type lstm --units 128 --layers 2 --bidirectional
python main.py model create --type hybrid_attention --config configs/modelConfigs/hybridConfig.yaml

# Create ensemble
python main.py model create --type voting --models rf,xgboost,svm --voting soft
python main.py model create --type stacking --base-models rf,xgboost --meta-model logistic

# Create from config
python main.py model create --config configs/modelConfigs/modelConfig.yaml
```

### Save/Load Models
```bash
# Save model
python main.py model save --name my_model --output models/savedModels/my_model.pkl

# Load model
python main.py model load --path models/savedModels/my_model.pkl

# List saved models
python main.py model saved --list

# Delete model
python main.py model delete --name my_model
```

### Model Comparison
```bash
# Compare multiple models
python main.py model compare --models rf,xgboost,svm,lstm --metric accuracy

# Compare with visualization
python main.py model compare --models rf,xgboost,svm --visualize --metrics accuracy,f1,auc
```

---

## 5. Training Commands

### Train Model
```bash
# Basic training
python main.py train --model random_forest --epochs 100

# Training with validation split
python main.py train --model cnn --epochs 50 --validation-split 0.2

# Training with callbacks
python main.py train --model lstm --epochs 100 --callbacks early_stop,checkpoint,tensorboard

# Training with custom optimizer
python main.py train --model transformer --optimizer adam --learning-rate 0.001 --epochs 50

# Training with scheduler
python main.py train --model cnn --scheduler cosine_annealing --T-max 50

# Training with config
python main.py train --config configs/trainingConfigs/trainingConfig.yaml
```

### Resume Training
```bash
# Resume from checkpoint
python main.py train resume --checkpoint outputs/checkpoints/model_epoch_30.pt --epochs 100
```

### Training Monitoring
```bash
# Launch TensorBoard
python main.py train monitor --tensorboard --logdir outputs/logs/

# Track with MLflow
python main.py train monitor --mlflow --experiment-name my_experiment

# Track with W&B
python main.py train monitor --wandb --project my_project
```

---

## 6. Tuning Commands

### Hyperparameter Tuning
```bash
# Grid Search
python main.py tune --method grid --model random_forest --param-grid configs/tuningConfigs/rf_grid.yaml

# Random Search
python main.py tune --method random --model xgboost --n-iter 50 --cv 5

# Bayesian Optimization
python main.py tune --method bayesian --model svm --n-calls 100 --cv 5

# Optuna
python main.py tune --method optuna --model lstm --n-trials 100 --timeout 3600

# Hyperband
python main.py tune --method hyperband --model cnn --max-iter 81 --eta 3

# Compare tuning methods
python main.py tune --compare grid,random,bayesian --model xgboost --budget 100
```

### Cross-Validation
```bash
# K-Fold CV
python main.py tune cv --method kfold --k 5 --model random_forest

# Stratified K-Fold
python main.py tune cv --method stratified --k 10 --model svm

# Time Series CV
python main.py tune cv --method timeseries --n-splits 5 --model lstm

# Nested CV
python main.py tune cv --method nested --outer-cv 5 --inner-cv 3 --model xgboost

# Custom CV strategy
python main.py tune cv --config configs/tuningConfigs/crossValidationConfig.yaml
```

### AutoML
```bash
# Auto-sklearn
python main.py tune automl --method autosklearn --time-limit 3600

# TPOT
python main.py tune automl --method tpot --generations 100 --population-size 100

# H2O AutoML
python main.py tune automl --method h2o --max-models 20 --max-runtime-secs 3600
```

---

## 7. Evaluation Commands

### Calculate Metrics
```bash
# All classification metrics
python main.py evaluate metrics --model random_forest --all

# Specific metrics
python main.py evaluate metrics --model xgboost --metrics accuracy,precision,recall,f1,auc

# IDS-specific metrics
python main.py evaluate metrics --model cnn --metrics detection_rate,fpr,fnr,alert_accuracy

# Confusion matrix
python main.py evaluate confusion --model svm --normalize

# ROC curve
python main.py evaluate roc --model random_forest --plot

# PR curve
python main.py evaluate pr --model xgboost --plot
```

### Visualizations
```bash
# Confusion matrix plot
python main.py evaluate plot confusion --model random_forest --save outputs/visualizations/

# ROC curves
python main.py evaluate plot roc --model xgboost --save outputs/visualizations/

# PR curves
python main.py evaluate plot pr --model svm --save outputs/visualizations/

# Learning curves
python main.py evaluate plot learning --model cnn --save outputs/visualizations/

# Feature importance
python main.py evaluate plot importance --model random_forest --top-n 20 --save outputs/visualizations/

# Metrics bar chart
python main.py evaluate plot metrics-bar --model xgboost --save outputs/visualizations/

# Metrics radar chart
python main.py evaluate plot metrics-radar --models rf,xgboost,svm --save outputs/visualizations/

# Per-class metrics
python main.py evaluate plot per-class --model random_forest --save outputs/visualizations/

# All visualizations
python main.py evaluate plot all --model xgboost --save outputs/visualizations/
```

### Reports
```bash
# Classification report
python main.py evaluate report --model random_forest --format text

# HTML report
python main.py evaluate report --model xgboost --format html --output outputs/reports/

# PDF report
python main.py evaluate report --model svm --format pdf --output outputs/reports/

# JSON report
python main.py evaluate report --model cnn --format json --output outputs/reports/

# Comparison report
python main.py evaluate report compare --models rf,xgboost,svm,cnn --output outputs/reports/
```

### Explainability
```bash
# SHAP explanations
python main.py evaluate explain shap --model xgboost --plot summary,dependence

# LIME explanations
python main.py evaluate explain lime --model random_forest --instance 0

# Grad-CAM (for CNNs)
python main.py evaluate explain gradcam --model cnn --layer conv3 --instance 0

# Integrated Gradients
python main.py evaluate explain integrated-gradients --model transformer --instance 0
```

### Complete Evaluation
```bash
# Run complete evaluation pipeline
python main.py evaluate run --model random_forest --config configs/evaluationConfigs/evaluationConfig.yaml

# Interactive evaluation
python main.py evaluate interactive --model xgboost
```

---

## 8. Inference Commands

### Single Prediction
```bash
# Predict from file
python main.py infer predict --model random_forest --input data/test/sample.csv

# Predict from data
python main.py infer predict --model xgboost --data '[1.2, 3.4, 5.6, ...]'

# Batch prediction
python main.py infer predict --model svm --input data/test/batch.csv --output predictions.csv
```

### Live Inference
```bash
# Live traffic capture
python main.py infer live --model cnn --interface eth0 --duration 60

# Real-time detection
python main.py infer stream --model lstm --source pcap_stream
```

### Model Serving
```bash
# Start API server
python main.py infer serve --model random_forest --port 8000 --workers 4

# gRPC server
python main.py infer serve --model xgboost --grpc --port 50051
```

---

## 9. Pipeline Commands

### Run Pipelines
```bash
# Data pipeline
python main.py pipeline run data --config configs/pipeline_config.yaml

# Preprocessing pipeline
python main.py pipeline run preprocess --config configs/pipeline_config.yaml

# Feature pipeline
python main.py pipeline run features --config configs/pipeline_config.yaml

# Training pipeline
python main.py pipeline run train --config configs/pipeline_config.yaml

# Evaluation pipeline
python main.py pipeline run evaluate --config configs/pipeline_config.yaml

# End-to-end pipeline
python main.py pipeline run end-to-end --config configs/pipeline_config.yaml
```

### Pipeline Management
```bash
# List pipelines
python main.py pipeline list

# Show pipeline status
python main.py pipeline status --name my_pipeline

# Resume pipeline
python main.py pipeline resume --name my_pipeline --from-step feature_engineering

# Cancel pipeline
python main.py pipeline cancel --name my_pipeline
```

### Pipeline Visualization
```bash
# Visualize pipeline
python main.py pipeline visualize --name my_pipeline --output pipeline_graph.png

# Show execution timeline
python main.py pipeline timeline --name my_pipeline
```

---

## 10. Utility Commands

### Configuration
```bash
# Show configuration
python main.py config show

# Edit configuration
python main.py config edit --file configs/dataConfigs/loaderConfig.yaml

# Validate configuration
python main.py config validate --file configs/pipeline_config.yaml

# Create default configuration
python main.py config init --output my_config.yaml
```

### Logging
```bash
# View logs
python main.py logs view --tail 100

# Clear logs
python main.py logs clear

# Set log level
python main.py logs level --set DEBUG
```

### System Info
```bash
# Show system information
python main.py system info

# Check GPU availability
python main.py system gpu

# Show dependencies
python main.py system dependencies

# Health check
python main.py system health
```

### Data Management
```bash
# Clean cache
python main.py utils clean-cache

# Cleanup old files
python main.py utils cleanup --older-than 30days

# Export data
python main.py utils export --format parquet --output data/export/
```

---

## 11. Interactive Mode

### Start Interactive Mode
```bash
# Launch interactive CLI
python main.py interactive

# Launch with specific module
python main.py interactive --module features
```

### Interactive Features
- Menu-based navigation with arrow keys
- Auto-completion for commands
- Command history
- Inline help and examples
- Visual progress bars and tables
- Colored output
- Configuration wizard

---

## 🎨 Command Options

### Global Options
```bash
--verbose, -v          # Verbose output
--quiet, -q            # Quiet mode (errors only)
--log-file PATH        # Log to file
--config PATH          # Configuration file
--help, -h             # Show help
--version              # Show version
--dry-run              # Simulate without execution
--output-format FORMAT # Output format (text/json/yaml)
```

### Common Flags
```bash
--save                 # Save results
--visualize            # Create visualizations
--plot                 # Generate plots
--report               # Generate report
--compare              # Compare multiple items
--interactive          # Interactive mode
--force                # Force overwrite
--parallel             # Parallel execution
--gpu                  # Use GPU if available
```

---

## 📚 Examples by Use Case

### Complete Workflow Example
```bash
# 1. Load data
python main.py data load --type csv --path data/raw/csv/dataset.csv

# 2. Preprocess
python main.py preprocess run --config configs/dataConfigs/preprocessingConfig.yaml

# 3. Feature engineering
python main.py features engineer --all
python main.py features select --method rfe --k 50

# 4. Train model
python main.py train --model random_forest --tune --cv 5

# 5. Evaluate
python main.py evaluate run --model random_forest --all --report

# 6. Predict
python main.py infer predict --model random_forest --input data/test/new_data.csv
```

### Quick Model Comparison
```bash
python main.py model compare \
  --models rf,xgboost,svm,cnn \
  --data data/processed/cleaned_data.csv \
  --metrics accuracy,f1,auc \
  --visualize \
  --report \
  --output outputs/comparison/
```

### Hyperparameter Tuning Workflow
```bash
# 1. Define search space (in config file)
# 2. Run tuning
python main.py tune --method bayesian \
  --model xgboost \
  --config configs/tuningConfigs/xgboost_search.yaml \
  --cv 5 \
  --n-calls 100

# 3. Get best parameters
python main.py tune best --show

# 4. Train with best parameters
python main.py train --model xgboost --use-best-params
```

---

## 🚀 Tips & Best Practices

1. **Use configuration files** for complex operations instead of long command lines
2. **Enable logging** for debugging: `--log-file outputs/logs/pipeline.log`
3. **Dry-run first** to validate: `--dry-run`
4. **Use parallel execution** for multiple models: `--parallel --workers 4`
5. **Save intermediate results** to avoid recomputation
6. **Use interactive mode** for exploration and experimentation
7. **Monitor training** with TensorBoard or MLflow
8. **Version your models** using the model registry
9. **Create reports** for documentation and sharing
10. **Leverage GPU** when available: `--gpu`

---

## 📞 Getting Help

```bash
# General help
python main.py --help

# Command-specific help
python main.py [command] --help

# Example:
python main.py train --help
python main.py features select --help

# Show examples
python main.py [command] --examples

# Interactive documentation
python main.py docs --interactive
```

---

## 🔗 Quick Links

- **Full Documentation**: `docs/userGuide/`
- **API Reference**: `docs/apiDocs/`
- **Configuration Templates**: `configs/`
- **Example Notebooks**: `notebooks/tutorials/`
- **Architecture Diagrams**: `docs/architectureDiagrams/`

---

**Happy Modeling! 🚀**
