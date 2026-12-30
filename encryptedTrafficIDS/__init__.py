"""
Encrypted Traffic IDS
======================
Machine Learning-based Intrusion Detection System for Encrypted Network Traffic.

A comprehensive, enterprise-grade ML pipeline for detecting intrusions in encrypted
network traffic using hybrid deep learning architectures and ensemble methods.

Modules:
--------
- config: YAML configuration management
- features: Data loading, preprocessing, feature extraction and engineering
- models: Deep learning architectures and ensemble models
- training: Model training with callbacks and schedulers
- tuning: Hyperparameter optimization and cross-validation
- evaluation: Metrics calculation and visualization

Example Usage:
--------------
```python
from encryptedTrafficIDS.features import DataLoaderService
from encryptedTrafficIDS.models import ArchitectureService, EnsembleService
from encryptedTrafficIDS.training import TrainingService
from encryptedTrafficIDS.tuning import TuningService
from encryptedTrafficIDS.evaluation import EvaluationService

# Load data
dataService = DataLoaderService()
X_train, X_test, y_train, y_test = dataService.loadAndSplit("path/to/data.csv")

# Build model
archService = ArchitectureService()
model = archService.createArchitecture("cnn_bilstm_attention", inputDim=100, numClasses=2)

# Train
trainService = TrainingService()
history = trainService.quickTrain(model, X_train, y_train, epochs=100)

# Evaluate
evalService = EvaluationService()
report = evalService.fullEvaluation("CNNBiLSTMAttention", y_test, predictions, probabilities)
```

Author: P22 Research Team
Version: 1.0.0
"""

__version__ = "1.0.0"
__author__ = "P22 Research Team"

# Configuration
from config import (
    Config,
    DataConfig,
    FeatureConfig,
    ModelConfig,
    TrainingConfig,
    EvaluationConfig
)

# Features
from features import (
    # Data Loaders
    DataLoaderService,
    BaseDataLoader,
    CSVDataLoader,
    ARFFDataLoader,
    PcapDataLoader,
    
    # Preprocessing
    PreprocessingService,
    BasePreprocessor,
    StandardScalerPreprocessor,
    MinMaxScalerPreprocessor,
    RobustScalerPreprocessor,
    LabelEncoderPreprocessor,
    
    # Feature Extraction
    FeatureExtractionService,
    BaseFeatureExtractor,
    StatisticalFeatureExtractor,
    FlowFeatureExtractor,
    PacketFeatureExtractor,
    
    # Feature Selection
    FeatureSelectionService,
    BaseFeatureSelector,
    VarianceThresholdSelector,
    MutualInfoSelector,
    RFESelector,
    
    # Feature Engineering
    FeatureEngineeringService,
    BaseFeatureEngineer,
    PolynomialFeatureEngineer,
    InteractionFeatureEngineer,
    TemporalFeatureEngineer
)

# Models
from models import (
    # Architectures
    ArchitectureService,
    ArchitectureFactory,
    CNNBiLSTMAttention,
    CNNTransformer,
    MultiHeadAttention,
    TransformerEncoder,
    VanillaAutoencoder,
    VariationalAutoencoder,
    
    # Ensemble
    EnsembleService,
    EnsembleFactory,
    RandomForestClassifier,
    XGBoostClassifier,
    LightGBMClassifier,
    CatBoostClassifier,
    VotingEnsemble,
    StackingEnsemble
)

# Training
from training import (
    TrainingService,
    TrainerFactory,
    PyTorchTrainer,
    TrainerConfig,
    TrainingHistory,
    EarlyStopping,
    ModelCheckpoint,
    LearningRateScheduler,
    TensorBoardLogger
)

# Tuning
from tuning import (
    TuningService,
    TunerFactory,
    CVFactory,
    GridSearchTuner,
    RandomSearchTuner,
    BayesianOptimizationTuner,
    StratifiedKFold,
    NestedCrossValidator,
    TuningPipeline
)

# Evaluation
from evaluation import (
    EvaluationService,
    MetricsFactory,
    VisualizerFactory,
    ClassificationMetricsCalculator,
    BinaryClassificationMetrics,
    ROCCurveCalculator,
    PRCurveCalculator,
    ConfusionMatrixVisualizer,
    ROCCurveVisualizer,
    MetricsBarVisualizer,
    EvaluationPipeline,
    EvaluationReport
)

__all__ = [
    # Version
    "__version__",
    "__author__",
    
    # Configuration
    "Config",
    "DataConfig",
    "FeatureConfig",
    "ModelConfig",
    "TrainingConfig",
    "EvaluationConfig",
    
    # Data Loading
    "DataLoaderService",
    "BaseDataLoader",
    "CSVDataLoader",
    "ARFFDataLoader",
    "PcapDataLoader",
    
    # Preprocessing
    "PreprocessingService",
    "BasePreprocessor",
    "StandardScalerPreprocessor",
    "MinMaxScalerPreprocessor",
    "RobustScalerPreprocessor",
    "LabelEncoderPreprocessor",
    
    # Feature Extraction
    "FeatureExtractionService",
    "BaseFeatureExtractor",
    "StatisticalFeatureExtractor",
    "FlowFeatureExtractor",
    "PacketFeatureExtractor",
    
    # Feature Selection
    "FeatureSelectionService",
    "BaseFeatureSelector",
    "VarianceThresholdSelector",
    "MutualInfoSelector",
    "RFESelector",
    
    # Feature Engineering
    "FeatureEngineeringService",
    "BaseFeatureEngineer",
    "PolynomialFeatureEngineer",
    "InteractionFeatureEngineer",
    "TemporalFeatureEngineer",
    
    # Models - Architectures
    "ArchitectureService",
    "ArchitectureFactory",
    "CNNBiLSTMAttention",
    "CNNTransformer",
    "MultiHeadAttention",
    "TransformerEncoder",
    "VanillaAutoencoder",
    "VariationalAutoencoder",
    
    # Models - Ensemble
    "EnsembleService",
    "EnsembleFactory",
    "RandomForestClassifier",
    "XGBoostClassifier",
    "LightGBMClassifier",
    "CatBoostClassifier",
    "VotingEnsemble",
    "StackingEnsemble",
    
    # Training
    "TrainingService",
    "TrainerFactory",
    "PyTorchTrainer",
    "TrainerConfig",
    "TrainingHistory",
    "EarlyStopping",
    "ModelCheckpoint",
    "LearningRateScheduler",
    "TensorBoardLogger",
    
    # Tuning
    "TuningService",
    "TunerFactory",
    "CVFactory",
    "GridSearchTuner",
    "RandomSearchTuner",
    "BayesianOptimizationTuner",
    "StratifiedKFold",
    "NestedCrossValidator",
    "TuningPipeline",
    
    # Evaluation
    "EvaluationService",
    "MetricsFactory",
    "VisualizerFactory",
    "ClassificationMetricsCalculator",
    "BinaryClassificationMetrics",
    "ROCCurveCalculator",
    "PRCurveCalculator",
    "ConfusionMatrixVisualizer",
    "ROCCurveVisualizer",
    "MetricsBarVisualizer",
    "EvaluationPipeline",
    "EvaluationReport"
]
