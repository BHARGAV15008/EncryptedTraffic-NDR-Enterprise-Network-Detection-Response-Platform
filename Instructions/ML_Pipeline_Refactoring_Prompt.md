# ML Pipeline Refactoring - Comprehensive Prompt

## Project Analysis Summary

**Current State:**
- 338 directories, 581 files
- Scattered model implementations across multiple locations
- Incomplete feature engineering modules
- Basic CLI interface needs enhancement
- Good foundation with loaders, preprocessing, configs, and deployment

**Target State:**
- Modular, independent components in separate folders
- Interactive CLI with advanced commands
- Complete feature engineering/extraction/selection pipeline
- All models in dedicated folders with tuning capabilities
- Comprehensive evaluation with all metrics and visualizations
- Single entry point (main.py) for all operations

---

## 🎯 REFACTORING OBJECTIVES

### 1. **PROJECT STRUCTURE CLEANUP**
```
Remove/Consolidate:
- Duplicate __pycache__ folders
- Redundant service folders (services/ vs individual service folders)
- Legacy scripts in cli/commands/legacyScripts/
- Scattered model files in services/

Preserve & Organize:
- All config files in configs/
- All data in data/
- Documentation in docs/
- Deployment files in deployment/
```

### 2. **MODULAR ARCHITECTURE REQUIREMENTS**

#### A. **Data Loaders Module** (`dataLoaders/`)
```
dataLoaders/
├── __init__.py
├── baseLoader/
│   ├── __init__.py
│   └── abstractDataLoader.py          # Base abstract class
├── csvLoader/
│   ├── __init__.py
│   └── csvLoader.py                   # CSV loading implementation
├── arffLoader/
│   ├── __init__.py
│   └── arffLoader.py                  # ARFF loading implementation
├── pcapLoader/
│   ├── __init__.py
│   └── pcapLoader.py                  # PCAP loading implementation
├── liveStreamLoader/
│   ├── __init__.py
│   └── liveStreamLoader.py            # Live traffic capture
├── autoDetectLoader/
│   ├── __init__.py
│   └── autoDetectFactory.py           # Auto-detect file type
└── loaderService/
    ├── __init__.py
    └── dataLoaderService.py           # Orchestrates all loaders

Features Required:
- Auto-detection of file type (CSV/ARFF/PCAP)
- CLI interactive mode for file selection
- Support for multiple file formats
- Validation after loading
- Memory-efficient chunked loading for large files
```

#### B. **Preprocessing Module** (`preprocessing/`)
```
preprocessing/
├── __init__.py
├── base/
│   ├── __init__.py
│   └── basePreprocessor.py            # Abstract base class
├── cleaners/
│   ├── __init__.py
│   ├── dataCleaner.py                 # Remove duplicates, nulls
│   └── outlierCleaner.py              # IQR, Z-score methods
├── encoders/
│   ├── __init__.py
│   ├── labelEncoder.py                # Label encoding
│   ├── oneHotEncoder.py               # One-hot encoding
│   └── targetEncoder.py               # Target encoding
├── normalizers/
│   ├── __init__.py
│   ├── minMaxNormalizer.py
│   ├── standardNormalizer.py
│   └── robustNormalizer.py
├── scalers/
│   ├── __init__.py
│   ├── standardScaler.py
│   ├── minMaxScaler.py
│   └── robustScaler.py
├── balancers/
│   ├── __init__.py
│   ├── smoteBalancer.py               # SMOTE oversampling
│   ├── adasynnBalancer.py             # ADASYN
│   └── randomUndersampleBalancer.py   # Undersampling
├── missingValueHandlers/
│   ├── __init__.py
│   ├── meanImputer.py
│   ├── medianImputer.py
│   ├── knnImputer.py
│   └── iterativeImputer.py
├── transformers/
│   ├── __init__.py
│   ├── logTransformer.py
│   ├── powerTransformer.py
│   └── quantileTransformer.py
├── validators/
│   ├── __init__.py
│   └── dataValidator.py               # Schema validation
└── preprocessingService/
    ├── __init__.py
    └── preprocessingPipeline.py       # Orchestrates all preprocessing

CLI Support:
- Select preprocessing methods interactively
- Chain multiple preprocessing steps
- Save/load preprocessing pipelines
- Preview transformations before applying
```

#### C. **Feature Engineering Module** (`features/`) ⭐ **CRITICAL - NEEDS EXPANSION**
```
features/
├── __init__.py
├── base/
│   ├── __init__.py
│   └── baseFeatureEngineer.py         # Abstract base class
├── engineering/
│   ├── __init__.py
│   ├── statisticalFeatures.py         # Mean, std, variance, skew, kurtosis
│   ├── temporalFeatures.py            # Time-based features
│   ├── networkFeatures.py             # Network-specific features
│   ├── polynomialFeatures.py          # Polynomial combinations
│   ├── interactionFeatures.py         # Feature interactions
│   └── domainFeatures.py              # Domain-specific features
├── extraction/
│   ├── __init__.py
│   ├── pcaExtractor.py                # PCA dimensionality reduction
│   ├── ldaExtractor.py                # LDA
│   ├── kernelPcaExtractor.py          # Kernel PCA
│   ├── icaExtractor.py                # Independent Component Analysis
│   ├── nmfExtractor.py                # Non-negative Matrix Factorization
│   ├── autoencoderExtractor.py        # Deep learning-based extraction
│   └── tsneExtractor.py               # t-SNE
├── selection/
│   ├── __init__.py
│   ├── filterMethods/
│   │   ├── __init__.py
│   │   ├── varianceThreshold.py       # Remove low variance features
│   │   ├── correlationSelector.py     # Correlation-based selection
│   │   ├── chiSquareSelector.py       # Chi-square test
│   │   ├── mutualInfoSelector.py      # Mutual information
│   │   └── anovaSelector.py           # ANOVA F-test
│   ├── wrapperMethods/
│   │   ├── __init__.py
│   │   ├── rfeSelector.py             # Recursive Feature Elimination
│   │   ├── rfecvSelector.py           # RFE with CV
│   │   └── sequentialSelector.py      # Forward/Backward selection
│   ├── embeddedMethods/
│   │   ├── __init__.py
│   │   ├── lassoSelector.py           # L1 regularization
│   │   ├── ridgeSelector.py           # L2 regularization
│   │   ├── elasticNetSelector.py      # Elastic Net
│   │   ├── treeSelector.py            # Tree-based importance
│   │   └── xgboostSelector.py         # XGBoost importance
│   └── hybridMethods/
│       ├── __init__.py
│       └── boruta.py                  # Boruta algorithm
├── importance/
│   ├── __init__.py
│   ├── permutationImportance.py
│   ├── shapImportance.py
│   └── gainImportance.py
└── featureService/
    ├── __init__.py
    └── featureEngineeringPipeline.py  # Orchestrates all feature operations

CLI Support:
- Select feature engineering methods
- Select feature extraction algorithms
- Select feature selection techniques
- Compare multiple selection methods
- Visualize feature importance
- Export selected features
```

#### D. **Models Module** (`models/`) ⭐ **CRITICAL - REORGANIZE**
```
models/
├── __init__.py
├── base/
│   ├── __init__.py
│   ├── baseModel.py                   # Abstract model class
│   └── modelInterface.py              # Common interface
├── traditional/
│   ├── __init__.py
│   ├── randomForest/
│   │   ├── __init__.py
│   │   ├── randomForestModel.py
│   │   └── randomForestConfig.yaml
│   ├── decisionTree/
│   │   ├── __init__.py
│   │   ├── decisionTreeModel.py
│   │   └── decisionTreeConfig.yaml
│   ├── svm/
│   │   ├── __init__.py
│   │   ├── svmModel.py
│   │   └── svmConfig.yaml
│   ├── knn/
│   │   ├── __init__.py
│   │   ├── knnModel.py
│   │   └── knnConfig.yaml
│   ├── naiveBayes/
│   │   ├── __init__.py
│   │   ├── naiveBayesModel.py
│   │   └── naiveBayesConfig.yaml
│   ├── logisticRegression/
│   │   ├── __init__.py
│   │   ├── logisticRegressionModel.py
│   │   └── logisticRegressionConfig.yaml
│   └── xgboost/
│       ├── __init__.py
│       ├── xgboostModel.py
│       └── xgboostConfig.yaml
├── deepLearning/
│   ├── __init__.py
│   ├── cnn/
│   │   ├── __init__.py
│   │   ├── cnnModel.py
│   │   ├── cnn1d.py                   # 1D CNN for sequences
│   │   ├── cnn2d.py                   # 2D CNN for images
│   │   └── cnnConfig.yaml
│   ├── lstm/
│   │   ├── __init__.py
│   │   ├── lstmModel.py
│   │   ├── biLstm.py                  # Bidirectional LSTM
│   │   └── lstmConfig.yaml
│   ├── gru/
│   │   ├── __init__.py
│   │   ├── gruModel.py
│   │   └── gruConfig.yaml
│   ├── attention/
│   │   ├── __init__.py
│   │   ├── attentionModel.py
│   │   ├── selfAttention.py
│   │   ├── multiHeadAttention.py
│   │   └── attentionConfig.yaml
│   ├── transformer/
│   │   ├── __init__.py
│   │   ├── transformerModel.py
│   │   └── transformerConfig.yaml
│   ├── autoencoder/
│   │   ├── __init__.py
│   │   ├── autoencoderModel.py
│   │   ├── variationalAutoencoder.py
│   │   └── autoencoderConfig.yaml
│   └── hybrid/
│       ├── __init__.py
│       ├── cnnLstm.py                 # CNN + LSTM
│       ├── cnnBiLstm.py               # CNN + BiLSTM
│       ├── hybridAttention.py         # Hybrid with attention
│       └── hybridConfig.yaml
├── ensemble/
│   ├── __init__.py
│   ├── voting/
│   │   ├── __init__.py
│   │   ├── hardVoting.py
│   │   └── softVoting.py
│   ├── bagging/
│   │   ├── __init__.py
│   │   └── baggingEnsemble.py
│   ├── boosting/
│   │   ├── __init__.py
│   │   ├── adaboost.py
│   │   ├── gradientBoosting.py
│   │   └── xgboostEnsemble.py
│   ├── stacking/
│   │   ├── __init__.py
│   │   └── stackingEnsemble.py
│   └── custom/
│       ├── __init__.py
│       └── customEnsemble.py          # Project-specific ensemble
├── adversarial/
│   ├── __init__.py
│   ├── fgsm/
│   │   ├── __init__.py
│   │   └── fgsmAttack.py
│   ├── pgd/
│   │   ├── __init__.py
│   │   └── pgdAttack.py
│   ├── defense/
│   │   ├── __init__.py
│   │   ├── adversarialTraining.py
│   │   └── robustModel.py
│   └── adversarialConfig.yaml
├── modelRegistry/
│   ├── __init__.py
│   ├── modelRegistry.py               # Track all models
│   └── versionControl.py              # Model versioning
├── modelService/
│   ├── __init__.py
│   ├── modelFactory.py                # Create models dynamically
│   ├── modelLoader.py                 # Load saved models
│   └── modelSaver.py                  # Save models
└── savedModels/
    ├── traditional/
    ├── deepLearning/
    ├── ensemble/
    └── adversarial/

CLI Support:
- Select model type interactively
- Configure hyperparameters
- Load pre-trained models
- Compare multiple models
- Model versioning
```

#### E. **Training Module** (`training/`)
```
training/
├── __init__.py
├── base/
│   ├── __init__.py
│   └── baseTrainer.py                 # Abstract trainer class
├── trainers/
│   ├── __init__.py
│   ├── traditionalTrainer.py          # For sklearn models
│   ├── pytorchTrainer.py              # For PyTorch models
│   ├── tensorflowTrainer.py           # For TensorFlow models
│   └── kerasTrainer.py                # For Keras models
├── callbacks/
│   ├── __init__.py
│   ├── earlyStoppingCallback.py
│   ├── modelCheckpointCallback.py
│   ├── reduceOnPlateauCallback.py
│   ├── tensorboardCallback.py
│   └── customCallbacks.py
├── optimizers/
│   ├── __init__.py
│   ├── adamOptimizer.py
│   ├── sgdOptimizer.py
│   ├── rmspropOptimizer.py
│   └── adamwOptimizer.py
├── losses/
│   ├── __init__.py
│   ├── crossEntropyLoss.py
│   ├── focalLoss.py
│   ├── diceLoss.py
│   └── customLosses.py
├── schedulers/
│   ├── __init__.py
│   ├── stepLRScheduler.py
│   ├── cosineAnnealingScheduler.py
│   └── exponentialScheduler.py
├── regularizers/
│   ├── __init__.py
│   ├── l1Regularizer.py
│   ├── l2Regularizer.py
│   ├── dropoutRegularizer.py
│   └── batchNormRegularizer.py
├── checkpointing/
│   ├── __init__.py
│   ├── checkpointManager.py
│   └── modelCheckpoint.py
├── experimentTracking/
│   ├── __init__.py
│   ├── mlflowTracker.py
│   ├── tensorboardTracker.py
│   └── wandbTracker.py
└── trainingService/
    ├── __init__.py
    └── trainingPipeline.py            # Orchestrates training

CLI Support:
- Configure training parameters
- Select optimizer, loss, scheduler
- Monitor training progress
- Resume from checkpoint
- Track experiments
```

#### F. **Tuning Module** (`tuning/`)
```
tuning/
├── __init__.py
├── hyperparameterTuning/
│   ├── __init__.py
│   ├── gridSearch/
│   │   ├── __init__.py
│   │   └── gridSearchCV.py
│   ├── randomSearch/
│   │   ├── __init__.py
│   │   └── randomSearchCV.py
│   ├── bayesianOptimization/
│   │   ├── __init__.py
│   │   ├── bayesianOptimizer.py
│   │   └── tpeOptimizer.py            # Tree-structured Parzen Estimator
│   ├── optuna/
│   │   ├── __init__.py
│   │   └── optunaOptimizer.py
│   ├── hyperband/
│   │   ├── __init__.py
│   │   └── hyperbandOptimizer.py
│   └── geneticAlgorithm/
│       ├── __init__.py
│       └── geneticOptimizer.py
├── crossValidation/
│   ├── __init__.py
│   ├── kFoldCV.py                     # K-Fold Cross Validation
│   ├── stratifiedKFoldCV.py           # Stratified K-Fold
│   ├── timeSeriesCV.py                # Time Series Split
│   ├── leaveOneOutCV.py               # Leave One Out
│   ├── nestedCV.py                    # Nested Cross Validation
│   └── customCV.py                    # Custom split strategies
├── autoML/
│   ├── __init__.py
│   ├── autoSklearn.py
│   ├── tpot.py
│   └── h2oAutoML.py
└── tuningService/
    ├── __init__.py
    └── tuningPipeline.py              # Orchestrates tuning

CLI Support:
- Select tuning method
- Configure search space
- Set CV strategy
- Monitor optimization progress
- Compare tuning results
```

#### G. **Evaluation Module** (`evaluation/`) ⭐ **CRITICAL - EXPAND**
```
evaluation/
├── __init__.py
├── metrics/
│   ├── __init__.py
│   ├── classification/
│   │   ├── __init__.py
│   │   ├── accuracy.py
│   │   ├── precision.py
│   │   ├── recall.py
│   │   ├── f1Score.py
│   │   ├── rocAuc.py
│   │   ├── prAuc.py
│   │   ├── matthewsCorr.py
│   │   ├── cohenKappa.py
│   │   └── multiclassMetrics.py
│   ├── regression/
│   │   ├── __init__.py
│   │   ├── mse.py
│   │   ├── rmse.py
│   │   ├── mae.py
│   │   ├── r2Score.py
│   │   └── mape.py
│   ├── ids/
│   │   ├── __init__.py
│   │   ├── detectionRate.py
│   │   ├── falsePositiveRate.py
│   │   ├── falseNegativeRate.py
│   │   ├── alertAccuracy.py
│   │   └── threatScore.py
│   └── custom/
│       ├── __init__.py
│       └── customMetrics.py
├── confusionMatrix/
│   ├── __init__.py
│   ├── binaryConfusionMatrix.py
│   ├── multiclassConfusionMatrix.py
│   └── normalizedConfusionMatrix.py
├── visualizations/
│   ├── __init__.py
│   ├── confusionMatrixPlot.py         # Confusion matrix heatmap
│   ├── rocCurvePlot.py                # ROC curves
│   ├── prCurvePlot.py                 # Precision-Recall curves
│   ├── learningCurvePlot.py           # Learning curves
│   ├── validationCurvePlot.py         # Validation curves
│   ├── featureImportancePlot.py       # Feature importance
│   ├── metricsBarPlot.py              # Metrics comparison bars
│   ├── metricsRadarPlot.py            # Radar chart for metrics
│   ├── classDistributionPlot.py       # Class distribution
│   ├── perClassMetricsPlot.py         # Per-class performance
│   ├── thresholdTuningPlot.py         # Threshold optimization
│   ├── calibrationPlot.py             # Calibration curve
│   ├── residualPlot.py                # For regression
│   └── compareModelsPlot.py           # Multi-model comparison
├── reports/
│   ├── __init__.py
│   ├── classificationReport.py        # Detailed classification report
│   ├── performanceReport.py           # Overall performance
│   ├── compareReport.py               # Model comparison report
│   ├── htmlReport.py                  # HTML formatted report
│   ├── pdfReport.py                   # PDF report generation
│   └── jsonReport.py                  # JSON export
├── explainability/
│   ├── __init__.py
│   ├── shap/
│   │   ├── __init__.py
│   │   ├── shapExplainer.py
│   │   ├── shapSummary.py
│   │   └── shapDependence.py
│   ├── lime/
│   │   ├── __init__.py
│   │   └── limeExplainer.py
│   ├── gradCAM/
│   │   ├── __init__.py
│   │   └── gradCAMExplainer.py
│   └── integratedGradients/
│       ├── __init__.py
│       └── integratedGradientsExplainer.py
└── evaluationService/
    ├── __init__.py
    └── evaluationPipeline.py          # Orchestrates evaluation

CLI Support:
- Generate all metrics
- Create all visualizations
- Export reports in multiple formats
- Compare multiple models
- Interactive metric exploration
```

#### H. **CLI Module** (`cli/`) ⭐ **CRITICAL - ENHANCE**
```
cli/
├── __init__.py
├── main.py                            # Main CLI entry point
├── commands/
│   ├── __init__.py
│   ├── dataCommands.py                # Data loading commands
│   ├── preprocessCommands.py          # Preprocessing commands
│   ├── featureCommands.py             # Feature engineering commands
│   ├── modelCommands.py               # Model commands
│   ├── trainCommands.py               # Training commands
│   ├── tuneCommands.py                # Tuning commands
│   ├── evaluateCommands.py            # Evaluation commands
│   ├── inferenceCommands.py           # Inference commands
│   ├── pipelineCommands.py            # Pipeline commands
│   └── utilityCommands.py             # Utility commands
├── prompts/
│   ├── __init__.py
│   ├── interactivePrompts.py          # Interactive user prompts
│   ├── menuPrompts.py                 # Menu-based selection
│   └── validationPrompts.py           # Input validation
├── validators/
│   ├── __init__.py
│   ├── inputValidator.py              # Validate user input
│   └── configValidator.py             # Validate configurations
├── formatters/
│   ├── __init__.py
│   ├── tableFormatter.py              # Display tables
│   ├── progressFormatter.py           # Progress bars
│   └── colorFormatter.py              # Colored output
└── cliService/
    ├── __init__.py
    └── cliOrchestrator.py             # CLI orchestration

Features:
- Rich CLI with colors, tables, progress bars
- Interactive menus with arrow key navigation
- Auto-completion for commands
- Help system with examples
- Command history
- Configuration wizard
- Dry-run mode
```

#### I. **Pipelines Module** (`pipelines/`)
```
pipelines/
├── __init__.py
├── dataPipeline/
│   ├── __init__.py
│   └── dataPipeline.py                # Data loading pipeline
├── preprocessingPipeline/
│   ├── __init__.py
│   └── preprocessingPipeline.py       # Preprocessing pipeline
├── featurePipeline/
│   ├── __init__.py
│   └── featurePipeline.py             # Feature engineering pipeline
├── trainingPipeline/
│   ├── __init__.py
│   └── trainingPipeline.py            # Training pipeline
├── evaluationPipeline/
│   ├── __init__.py
│   └── evaluationPipeline.py          # Evaluation pipeline
├── inferencePipeline/
│   ├── __init__.py
│   └── inferencePipeline.py           # Inference pipeline
├── endToEndPipeline/
│   ├── __init__.py
│   └── endToEndPipeline.py            # Complete pipeline
└── pipelineService/
    ├── __init__.py
    ├── pipelineOrchestrator.py        # Orchestrates all pipelines
    └── pipelineConfig.py              # Pipeline configuration

Features:
- Chaining multiple pipelines
- Parallel execution where possible
- Pipeline caching
- Resume from failure
- Pipeline visualization
```

#### J. **Additional Required Modules**

##### **Configs Module** (`configs/`)
```
configs/
├── __init__.py
├── dataConfigs/
│   ├── loaderConfig.yaml
│   ├── preprocessingConfig.yaml
│   └── dataConfig.yaml
├── featureConfigs/
│   ├── engineeringConfig.yaml
│   ├── extractionConfig.yaml
│   └── selectionConfig.yaml
├── modelConfigs/
│   ├── traditionalModelsConfig.yaml
│   ├── deepLearningModelsConfig.yaml
│   ├── ensembleConfig.yaml
│   └── adversarialConfig.yaml
├── trainingConfigs/
│   ├── trainingConfig.yaml
│   ├── optimizerConfig.yaml
│   └── callbackConfig.yaml
├── tuningConfigs/
│   ├── hyperparameterConfig.yaml
│   └── crossValidationConfig.yaml
├── evaluationConfigs/
│   ├── metricsConfig.yaml
│   └── visualizationConfig.yaml
├── deploymentConfigs/
│   ├── deploymentConfig.yaml
│   └── servingConfig.yaml
└── loggingConfigs/
    └── loggingConfig.yaml
```

##### **Notebooks Module** (`notebooks/`)
```
notebooks/
├── __init__.py
├── exploratory/
│   ├── data_exploration.ipynb
│   ├── feature_analysis.ipynb
│   └── visualization.ipynb
├── experiments/
│   ├── model_experiments.ipynb
│   ├── hyperparameter_tuning.ipynb
│   └── feature_selection.ipynb
├── results/
│   ├── model_comparison.ipynb
│   └── final_results.ipynb
└── tutorials/
    ├── getting_started.ipynb
    └── advanced_usage.ipynb
```

##### **Deployment Module** (`deployment/`)
```
deployment/
├── __init__.py
├── docker/
│   ├── Dockerfile
│   ├── docker-compose.yml
│   └── docker-entrypoint.sh
├── kubernetes/
│   ├── deployment.yaml
│   ├── service.yaml
│   └── helmChart/
├── ciCd/
│   ├── .github/
│   │   └── workflows/
│   │       ├── ci.yml
│   │       └── cd.yml
│   └── .gitlab-ci.yml
├── monitoring/
│   ├── prometheus/
│   │   └── prometheus.yml
│   ├── grafana/
│   │   └── dashboards/
│   └── alerting/
│       └── rules.yml
├── api/
│   ├── fastapi_app.py
│   ├── flask_app.py
│   └── grpc_server.py
└── deploymentService/
    ├── __init__.py
    └── deploymentPipeline.py
```

---

## 🚀 IMPLEMENTATION REQUIREMENTS

### 1. **Main Entry Point (main.py)**
```python
# /main.py or /cli/main.py

"""
Main entry point for the ML Pipeline
Provides interactive CLI for all operations
"""

Features Required:
1. Command-line argument parsing (argparse/click/typer)
2. Interactive menu system
3. Configuration loading
4. Logging setup
5. Pipeline orchestration
6. Error handling and recovery

Example Commands:
$ python main.py --help
$ python main.py data load --type csv --path data/raw/csv/
$ python main.py data preprocess --config configs/dataConfigs/preprocessingConfig.yaml
$ python main.py features engineer --methods statistical,temporal
$ python main.py features select --method rfe --k 50
$ python main.py model train --model random_forest --tune
$ python main.py model evaluate --model random_forest --metrics all --visualize
$ python main.py pipeline run --config configs/pipeline_config.yaml
$ python main.py inference predict --model random_forest --data data/test.csv
$ python main.py interactive  # Start interactive mode
```

### 2. **CLI Interactive Features**
```
Required CLI Capabilities:

1. Interactive Mode:
   - Menu-based navigation
   - Arrow key selection
   - Auto-completion
   - Command history

2. Visual Elements:
   - Progress bars (tqdm/rich)
   - Colored output (colorama/rich)
   - Tables (tabulate/rich)
   - Spinners for long operations

3. User Guidance:
   - Inline help
   - Examples for each command
   - Validation with helpful error messages
   - Suggestions for corrections

4. Configuration:
   - Interactive configuration wizard
   - Save/load configurations
   - Override via CLI arguments
   - Environment variable support

5. Output Management:
   - Verbosity levels (--verbose, --quiet)
   - Log to file and console
   - JSON output mode for scripting
   - Summary reports
```

### 3. **Code Quality Requirements**
```
1. Documentation:
   - Docstrings for all classes and functions
   - Type hints throughout
   - README for each module
   - Usage examples

2. Testing:
   - Unit tests for each module
   - Integration tests for pipelines
   - Test coverage > 80%

3. Code Style:
   - Follow PEP 8
   - Use black for formatting
   - Use flake8 for linting
   - Use mypy for type checking

4. Error Handling:
   - Comprehensive exception handling
   - Custom exception classes
   - Graceful degradation
   - Helpful error messages

5. Logging:
   - Structured logging
   - Different log levels
   - Rotation policy
   - Separate logs for different modules
```

### 4. **Performance Requirements**
```
1. Memory Efficiency:
   - Chunked data loading
   - Generators for large datasets
   - Memory profiling
   - Garbage collection optimization

2. Computation Efficiency:
   - Vectorized operations
   - Parallel processing where possible
   - GPU utilization for deep learning
   - Caching intermediate results

3. I/O Optimization:
   - Efficient file formats (parquet, feather)
   - Compressed storage
   - Lazy loading
   - Asynchronous I/O where applicable
```

---

## 📋 STEP-BY-STEP REFACTORING PLAN

### Phase 1: Analysis & Cleanup
1. ✅ Analyze current structure (DONE)
2. Identify files to remove:
   - [ ] Remove all `__pycache__` folders
   - [ ] Remove `cli/commands/legacyScripts/`
   - [ ] Consolidate duplicate service folders
3. Identify files to preserve:
   - [ ] All config files
   - [ ] All data files
   - [ ] Documentation
   - [ ] Deployment files

### Phase 2: Core Modules
4. [ ] Refactor Data Loaders:
   - Keep existing loaders (CSV, ARFF, PCAP)
   - Enhance with CLI support
   - Add validation
   - Create unified service

5. [ ] Refactor Preprocessing:
   - Organize into categories
   - Add missing methods
   - Create service layer
   - Add CLI integration

6. [ ] **Create Features Module (NEW):**
   - Feature Engineering
   - Feature Extraction
   - Feature Selection
   - Feature Service

7. [ ] Refactor Models:
   - Reorganize by type
   - Create base classes
   - Add missing models
   - Implement factory pattern

### Phase 3: Training & Tuning
8. [ ] Enhance Training:
   - Add callbacks
   - Add optimizers
   - Add schedulers
   - Create training service

9. [ ] Enhance Tuning:
   - Add multiple tuning methods
   - Add cross-validation strategies
   - Create tuning service

### Phase 4: Evaluation
10. [ ] **Expand Evaluation (CRITICAL):**
    - All classification metrics
    - All visualizations
    - Report generation
    - Model comparison

### Phase 5: CLI & Integration
11. [ ] **Create Advanced CLI:**
    - Interactive commands
    - Visual elements
    - Configuration wizard
    - Help system

12. [ ] **Create main.py:**
    - Argument parsing
    - Pipeline orchestration
    - Error handling

### Phase 6: Documentation & Testing
13. [ ] Documentation:
    - Module READMEs
    - API documentation
    - User guide
    - Developer guide

14. [ ] Testing:
    - Unit tests
    - Integration tests
    - Performance tests

---

## 🎨 CLI DESIGN EXAMPLES

### Example 1: Interactive Menu
```
╔════════════════════════════════════════════════════╗
║      ML Pipeline - Main Menu                       ║
╚════════════════════════════════════════════════════╝

What would you like to do?
  > 1. Load Data
    2. Preprocess Data
    3. Feature Engineering
    4. Train Model
    5. Evaluate Model
    6. Run Complete Pipeline
    7. Inference
    8. Configuration
    9. Exit

Use ↑↓ arrows to navigate, Enter to select
```

### Example 2: Feature Selection
```
╔════════════════════════════════════════════════════╗
║      Feature Selection                             ║
╚════════════════════════════════════════════════════╝

Select feature selection method:
  > Filter Methods
    - Variance Threshold
    - Correlation
    - Chi-Square
    - Mutual Information
    - ANOVA

  > Wrapper Methods
    - RFE
    - RFECV
    - Sequential Selection

  > Embedded Methods
    - Lasso
    - Ridge
    - Tree-based
    - XGBoost

  > Hybrid Methods
    - Boruta

[Space] to select, [Enter] to confirm
```

### Example 3: Progress Display
```
╔════════════════════════════════════════════════════╗
║      Training Random Forest                        ║
╚════════════════════════════════════════════════════╝

Data Loading:      ████████████████████ 100% [2.3s]
Preprocessing:     ████████████████████ 100% [5.1s]
Feature Selection: ████████████████████ 100% [12.4s]
Training:          ████████████░░░░░░░░  65% [45.2s]

Current Status:
  - Epoch: 65/100
  - Accuracy: 0.94
  - Loss: 0.23
  - Time Remaining: ~24s
```

---

## 📝 FILE ORGANIZATION CHECKLIST

### Essential Files to Create:
- [ ] `/main.py` - Main entry point
- [ ] `/features/` - Complete feature module (NEW)
- [ ] `/models/` - Reorganized models (ALL SUBDIRECTORIES)
- [ ] `/evaluation/visualizations/` - All visualization files
- [ ] `/cli/commands/` - All CLI command files
- [ ] `/cli/formatters/` - CLI formatting utilities
- [ ] `/README.md` - Project README
- [ ] `/setup.py` or `/pyproject.toml` - Package setup

### Files to Preserve:
- [ ] All configs in `/configs/`
- [ ] All data in `/data/`
- [ ] All documentation in `/docs/`
- [ ] All deployment files in `/deployment/`
- [ ] `/requirements.txt`

### Files to Remove:
- [ ] All `__pycache__/` directories
- [ ] `/cli/commands/legacyScripts/`
- [ ] Duplicate service folders
- [ ] Unused scripts

---

## 🔧 TECHNOLOGY STACK

### Core Libraries:
```python
# Data Handling
pandas
numpy
scipy
scikit-learn

# Deep Learning
torch
tensorflow
keras

# Feature Engineering
category_encoders
feature_engine
boruta

# Visualization
matplotlib
seaborn
plotly

# CLI
click / typer
rich
colorama
questionary
prompt_toolkit

# Configuration
pyyaml
python-dotenv
hydra-core

# Logging
loguru

# Model Management
mlflow
wandb

# API
fastapi
uvicorn

# Testing
pytest
pytest-cov

# Deployment
docker
kubernetes
```

---

## ✅ VALIDATION CRITERIA

### Success Criteria:
1. ✅ All modules are independent and modular
2. ✅ Single entry point (`main.py`) for all operations
3. ✅ Interactive CLI with rich features
4. ✅ Complete feature engineering pipeline
5. ✅ All models organized by type
6. ✅ Comprehensive evaluation with all metrics and visualizations
7. ✅ Support for multiple file types (CSV, ARFF, PCAP)
8. ✅ Hyperparameter tuning with multiple methods
9. ✅ Cross-validation support
10. ✅ Model saving and loading
11. ✅ Complete documentation
12. ✅ Test coverage > 80%

### Quality Checks:
- [ ] Code follows PEP 8
- [ ] All functions have docstrings
- [ ] Type hints throughout
- [ ] No circular dependencies
- [ ] All imports working
- [ ] All configurations loading correctly
- [ ] CLI commands all functional
- [ ] All pipelines executable
- [ ] Error handling comprehensive
- [ ] Logging properly configured

---

## 📚 NEXT STEPS

1. **Review this document** - Ensure all requirements are understood
2. **Create directory structure** - Set up all folders
3. **Implement base classes** - Create abstract base classes for each module
4. **Implement core modules** - Start with loaders, preprocessing, features
5. **Implement models** - Reorganize and create all model files
6. **Implement training & tuning** - Complete training and tuning modules
7. **Implement evaluation** - Create all metrics, visualizations, reports
8. **Create CLI** - Build interactive CLI with all commands
9. **Create main.py** - Implement main entry point
10. **Test & document** - Write tests and documentation
11. **Deploy** - Set up deployment infrastructure

---

## 💡 ADDITIONAL RECOMMENDATIONS

1. **Use Design Patterns:**
   - Factory Pattern for model creation
   - Strategy Pattern for algorithms
   - Observer Pattern for training callbacks
   - Singleton Pattern for configuration

2. **Implement Caching:**
   - Cache preprocessed data
   - Cache feature engineering results
   - Cache model predictions

3. **Add Monitoring:**
   - Track pipeline execution times
   - Monitor resource usage
   - Alert on failures

4. **Version Control:**
   - Git hooks for code quality
   - Semantic versioning
   - Changelog maintenance

5. **Continuous Integration:**
   - Automated testing
   - Code quality checks
   - Automated deployment

---

## 🎯 FINAL CHECKLIST

Before considering the refactoring complete:
- [ ] All modules independent and modular
- [ ] main.py implements all functionality
- [ ] CLI is interactive and user-friendly
- [ ] Feature engineering module complete
- [ ] All models organized properly
- [ ] Evaluation with all metrics and graphs
- [ ] Support for CSV, ARFF, PCAP files
- [ ] Hyperparameter tuning working
- [ ] Cross-validation implemented
- [ ] Model save/load working
- [ ] Notebooks created
- [ ] Deployment setup complete
- [ ] Configs organized
- [ ] Documentation complete
- [ ] Tests passing
- [ ] Code quality checks passing

---

**This document serves as the complete blueprint for refactoring your ML pipeline project. Follow it systematically to create a world-class, production-ready machine learning pipeline.**
