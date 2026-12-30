"""
Statistical Feature Extractor
Extracts statistical features from network flow data
"""

import pandas as pd
import numpy as np
from typing import List, Optional
from scipy import stats
import logging

logger = logging.getLogger(__name__)


class StatisticalFeatureExtractor:
    """
    Extracts statistical features (mean, std, min, max, percentiles, skewness, kurtosis)
    """
    
    def __init__(self, columns: Optional[List[str]] = None):
        """
        Initialize statistical feature extractor
        
        Args:
            columns: List of columns to extract features from (None for all numerical)
        """
        self.columns = columns
        self.featureNames = []
        
        logger.debug("StatisticalFeatureExtractor initialized")
    
    def extract(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Extract statistical features
        
        Args:
            data: Input DataFrame
            
        Returns:
            DataFrame with extracted statistical features
        """
        logger.info("Extracting statistical features...")
        
        # Select numerical columns
        if self.columns is None:
            numericalCols = data.select_dtypes(include=[np.number]).columns.tolist()
        else:
            numericalCols = [col for col in self.columns if col in data.columns]
        
        features = pd.DataFrame(index=data.index)
        self.featureNames = []
        
        for col in numericalCols:
            # Basic statistics
            features[f'{col}_mean'] = data[col]
            features[f'{col}_std'] = data[col].rolling(window=5, min_periods=1).std()
            features[f'{col}_min'] = data[col].rolling(window=5, min_periods=1).min()
            features[f'{col}_max'] = data[col].rolling(window=5, min_periods=1).max()
            
            # Percentiles
            features[f'{col}_q25'] = data[col].rolling(window=5, min_periods=1).quantile(0.25)
            features[f'{col}_q50'] = data[col].rolling(window=5, min_periods=1).quantile(0.50)
            features[f'{col}_q75'] = data[col].rolling(window=5, min_periods=1).quantile(0.75)
            
            # Higher order statistics
            features[f'{col}_skewness'] = data[col].rolling(window=5, min_periods=1).skew()
            features[f'{col}_kurtosis'] = data[col].rolling(window=5, min_periods=1).kurt()
            
            self.featureNames.extend([
                f'{col}_mean', f'{col}_std', f'{col}_min', f'{col}_max',
                f'{col}_q25', f'{col}_q50', f'{col}_q75',
                f'{col}_skewness', f'{col}_kurtosis'
            ])
        
        # Fill NaN values from rolling operations
        features = features.bfill().fillna(0)
        
        logger.info(f"Extracted {len(features.columns)} statistical features")
        
        return features
    
    def getFeatureNames(self) -> List[str]:
        """Get names of extracted features"""
        return self.featureNames.copy()
