"""
Evaluation Module
==================
Comprehensive model evaluation with metrics and visualization.
"""

# Metrics Calculators
from evaluation.metricsCalculators.baseMetrics import (
    MetricsConfig,
    MetricsResult,
    BaseMetricsCalculator
)

from evaluation.metricsCalculators.classificationMetrics import (
    ClassificationMetricsCalculator,
    BinaryClassificationMetrics,
    MultiClassMetrics,
    ThresholdMetrics,
    AnomalyDetectionMetrics
)

from evaluation.metricsCalculators.curveMetrics import (
    CurveData,
    ROCCurveCalculator,
    PRCurveCalculator,
    LiftCurveCalculator,
    CalibrationCurveCalculator,
    LearningCurveCalculator
)

# Visualization
from evaluation.visualization.baseVisualization import (
    VisualizationConfig,
    BaseVisualizer
)

from evaluation.visualization.confusionMatrixVisualization import (
    ConfusionMatrixVisualizer,
    BinaryConfusionVisualizer
)

from evaluation.visualization.curveVisualization import (
    ROCCurveVisualizer,
    PRCurveVisualizer,
    LearningCurveVisualizer,
    CalibrationCurveVisualizer
)

from evaluation.visualization.metricsVisualization import (
    MetricsBarVisualizer,
    MetricsRadarVisualizer,
    MetricsHeatmapVisualizer,
    PerClassMetricsVisualizer
)

from evaluation.visualization.featureVisualization import (
    FeatureImportanceVisualizer,
    FeatureDistributionVisualizer,
    DimensionalityReductionVisualizer
)

# Evaluation Service
from evaluation.evaluationService.evaluationService import (
    MetricsFactory,
    VisualizerFactory,
    EvaluationReport,
    EvaluationPipeline,
    EvaluationService,
    InteractiveEvaluationCLI
)

__all__ = [
    # Metrics - Base
    "MetricsConfig",
    "MetricsResult",
    "BaseMetricsCalculator",
    
    # Metrics - Classification
    "ClassificationMetricsCalculator",
    "BinaryClassificationMetrics",
    "MultiClassMetrics",
    "ThresholdMetrics",
    "AnomalyDetectionMetrics",
    
    # Metrics - Curves
    "CurveData",
    "ROCCurveCalculator",
    "PRCurveCalculator",
    "LiftCurveCalculator",
    "CalibrationCurveCalculator",
    "LearningCurveCalculator",
    
    # Visualization - Base
    "VisualizationConfig",
    "BaseVisualizer",
    
    # Visualization - Confusion Matrix
    "ConfusionMatrixVisualizer",
    "BinaryConfusionVisualizer",
    
    # Visualization - Curves
    "ROCCurveVisualizer",
    "PRCurveVisualizer",
    "LearningCurveVisualizer",
    "CalibrationCurveVisualizer",
    
    # Visualization - Metrics
    "MetricsBarVisualizer",
    "MetricsRadarVisualizer",
    "MetricsHeatmapVisualizer",
    "PerClassMetricsVisualizer",
    
    # Visualization - Features
    "FeatureImportanceVisualizer",
    "FeatureDistributionVisualizer",
    "DimensionalityReductionVisualizer",
    
    # Evaluation Service
    "MetricsFactory",
    "VisualizerFactory",
    "EvaluationReport",
    "EvaluationPipeline",
    "EvaluationService",
    "InteractiveEvaluationCLI"
]
