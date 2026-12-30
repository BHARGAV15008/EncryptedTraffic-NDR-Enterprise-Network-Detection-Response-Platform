"""
Hybrid CNN-BiLSTM-Attention Model
Enterprise-level deep learning model for encrypted traffic classification
"""

import torch
import torch.nn as nn
from typing import Optional, Tuple
import logging

logger = logging.getLogger(__name__)


class HybridCnnBiLstmAttention(nn.Module):
    """
    Hybrid model combining CNN, BiLSTM, and Multi-Head Attention
    Architecture: Input -> CNN -> BiLSTM -> Attention -> Classification
    """
    
    def __init__(
        self,
        inputFeatures: int,
        numClasses: int,
        seqLen: int = 10,
        cnnChannels: list = [64, 128, 256],
        lstmHidden: int = 128,
        numHeads: int = 8,
        dropout: float = 0.3,
        useFeatureAttention: bool = False
    ):
        """
        Initialize hybrid model
        
        Args:
            inputFeatures: Number of input features
            numClasses: Number of output classes
            seqLen: Sequence length for temporal modeling
            cnnChannels: List of CNN channel sizes
            lstmHidden: LSTM hidden size
            numHeads: Number of attention heads
            dropout: Dropout rate
            useFeatureAttention: Whether to use feature-level attention
        """
        super().__init__()
        
        self.inputFeatures = inputFeatures
        self.numClasses = numClasses
        self.seqLen = seqLen
        self.useFeatureAttention = useFeatureAttention
        
        # Feature Attention (optional)
        if useFeatureAttention:
            self.featureAttention = nn.Sequential(
                nn.Linear(inputFeatures, 64),
                nn.Tanh(),
                nn.Linear(64, inputFeatures),
                nn.Softmax(dim=-1)
            )
        
        # CNN Module
        self.cnnLayers = nn.ModuleList()
        inChannels = inputFeatures
        
        for outChannels in cnnChannels:
            convBlock = nn.Sequential(
                nn.Conv1d(inChannels, outChannels, kernel_size=3, padding=1),
                nn.BatchNorm1d(outChannels),
                nn.ReLU(),
                nn.Dropout(dropout)
            )
            self.cnnLayers.append(convBlock)
            inChannels = outChannels
        
        # MaxPooling layers
        self.maxPool1 = nn.MaxPool1d(kernel_size=2, stride=2)
        self.maxPool2 = nn.MaxPool1d(kernel_size=2, stride=2)
        
        self.cnnOutputChannels = cnnChannels[-1]
        
        # BiLSTM Module
        self.lstm1 = nn.LSTM(
            input_size=self.cnnOutputChannels,
            hidden_size=lstmHidden,
            num_layers=1,
            batch_first=True,
            bidirectional=True,
            dropout=0
        )
        
        self.lstm2 = nn.LSTM(
            input_size=lstmHidden * 2,  # Bidirectional
            hidden_size=lstmHidden,
            num_layers=1,
            batch_first=True,
            bidirectional=True,
            dropout=0
        )
        
        self.lstmDropout = nn.Dropout(dropout)
        
        self.lstmOutputSize = lstmHidden * 2  # Bidirectional
        
        # Multi-Head Attention
        self.multiHeadAttention = nn.MultiheadAttention(
            embed_dim=self.lstmOutputSize,
            num_heads=numHeads,
            dropout=dropout,
            batch_first=True
        )
        
        # Feed-Forward Network
        self.feedForward = nn.Sequential(
            nn.Linear(self.lstmOutputSize, 1024),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(1024, self.lstmOutputSize)
        )
        
        # Layer Normalization
        self.layerNorm1 = nn.LayerNorm(self.lstmOutputSize)
        self.layerNorm2 = nn.LayerNorm(self.lstmOutputSize)
        
        # Temporal Aggregation (Attention-based pooling)
        self.temporalAttention = nn.Sequential(
            nn.Linear(self.lstmOutputSize, 64),
            nn.Tanh(),
            nn.Linear(64, 1),
            nn.Softmax(dim=1)
        )
        
        # Classification Head
        self.classifier = nn.Sequential(
            nn.Linear(self.lstmOutputSize, 128),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(128, 64),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(64, numClasses)
        )
        
        logger.info(
            f"HybridCnnBiLstmAttention initialized: "
            f"inputFeatures={inputFeatures}, numClasses={numClasses}, "
            f"seqLen={seqLen}, cnnChannels={cnnChannels}, "
            f"lstmHidden={lstmHidden}, numHeads={numHeads}"
        )
    
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Forward pass
        
        Args:
            x: Input tensor (batch, seq_len, features) or (batch, features)
            
        Returns:
            Output logits (batch, num_classes)
        """
        batch_size = x.size(0)
        
        # Reshape if needed: (batch, features) -> (batch, seq_len, features)
        if x.dim() == 2:
            x = x.unsqueeze(1).repeat(1, self.seqLen, 1)
        
        # Feature Attention (optional)
        if self.useFeatureAttention:
            attentionWeights = self.featureAttention(x)
            x = x * attentionWeights
        
        # CNN Module: (batch, seq_len, features) -> (batch, features, seq_len)
        x = x.permute(0, 2, 1)
        
        # Conv Block 1
        x = self.cnnLayers[0](x)
        x = self.maxPool1(x)
        
        # Conv Block 2
        if len(self.cnnLayers) > 1:
            x = self.cnnLayers[1](x)
            x = self.maxPool2(x)
        
        # Conv Block 3
        if len(self.cnnLayers) > 2:
            x = self.cnnLayers[2](x)
        
        # Reshape for LSTM: (batch, channels, seq_len') -> (batch, seq_len', channels)
        x = x.permute(0, 2, 1)
        
        # BiLSTM Module
        x, _ = self.lstm1(x)
        x, _ = self.lstm2(x)
        x = self.lstmDropout(x)
        
        # Multi-Head Attention with residual connection
        attOut, _ = self.multiHeadAttention(x, x, x)
        x = self.layerNorm1(x + attOut)
        
        # Feed-Forward with residual connection
        ffOut = self.feedForward(x)
        x = self.layerNorm2(x + ffOut)
        
        # Temporal Aggregation (Attention-based pooling)
        attentionWeights = self.temporalAttention(x)  # (batch, seq_len', 1)
        x = torch.sum(x * attentionWeights, dim=1)  # (batch, lstm_output_size)
        
        # Classification
        logits = self.classifier(x)
        
        return logits
    
    def getNumParameters(self) -> int:
        """Get total number of trainable parameters"""
        return sum(p.numel() for p in self.parameters() if p.requires_grad)
    
    def getLayerInfo(self) -> dict:
        """Get information about model layers"""
        info = {
            'inputFeatures': self.inputFeatures,
            'numClasses': self.numClasses,
            'seqLen': self.seqLen,
            'cnnOutputChannels': self.cnnOutputChannels,
            'lstmOutputSize': self.lstmOutputSize,
            'numParameters': self.getNumParameters()
        }
        return info
    TemporalAttention = attentionModule_module.TemporalAttention
    FeatureAttention = attentionModule_module.FeatureAttention
except Exception as e:
    print(f"Error loading AttentionModule: {e}")
    sys.exit(1)

logger = logging.getLogger(__name__)


class HybridCnnBiLstmAttention(nn.Module):
    """
    Advanced Hybrid Model for Encrypted Traffic IDS
    Architecture: CNN -> BiLSTM -> Attention -> Classification
    """

            outputDim=lstmHiddenSize * 2
        )
        
        # Self-attention for feature weighting
        self.selfAttention = AttentionBlock(
            embedDim=lstmHiddenSize * 2,
            numHeads=attentionHeads,
            ffnDim=lstmHiddenSize * 4,
            dropout=dropout
        )
        
        # Temporal attention for sequence aggregation (optional)
        if useTemporalAttention:
            self.temporalAttention = TemporalAttention(
                hiddenDim=lstmHiddenSize * 2
            )
        
        # Classification head
        classifierInputDim = lstmHiddenSize * 2
        self.classifier = nn.Sequential(
            nn.Linear(classifierInputDim, lstmHiddenSize),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(lstmHiddenSize, lstmHiddenSize // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(lstmHiddenSize // 2, numClasses)
        )
        
        logger.info(f"Hybrid CNN-BiLSTM-Attention initialized: "
                   f"input_features={inputFeatures}, num_classes={numClasses}, "
                   f"cnn_channels={cnnChannels}, lstm_hidden={lstmHiddenSize}")
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Forward pass
        
        Args:
            x: Input tensor (batch, seq_len, input_features)
            
        Returns:
            logits: (batch, num_classes)
        """
        # Feature attention (optional)
        if self.useFeatureAttention:
            x, _ = self.featureAttention(x)
        
        # CNN spatial feature extraction
        cnnOut = self.cnn(x)  # (batch, seq_len', cnn_channels[-1])
        
        # BiLSTM temporal modeling
        lstmOut = self.biLstm(cnnOut)  # (batch, seq_len', lstm_hidden * 2)
        
        # Self-attention for feature weighting
        attnOut = self.selfAttention(lstmOut)  # (batch, seq_len', lstm_hidden * 2)
        
        # Temporal attention for aggregation
        if self.useTemporalAttention:
            context, _ = self.temporalAttention(attnOut)  # (batch, lstm_hidden * 2)
        else:
            # Use mean pooling
            context = attnOut.mean(dim=1)  # (batch, lstm_hidden * 2)
        
        # Classification
        logits = self.classifier(context)  # (batch, num_classes)
        
        return logits
    
    def extractFeatures(self, x: torch.Tensor) -> torch.Tensor:
        """
        Extract deep features without classification
        
        Args:
            x: Input tensor (batch, seq_len, input_features)
            
        Returns:
            features: (batch, lstm_hidden * 2)
        """
        if self.useFeatureAttention:
            x, _ = self.featureAttention(x)
        
        cnnOut = self.cnn(x)
        lstmOut = self.biLstm(cnnOut)
        attnOut = self.selfAttention(lstmOut)
        
        if self.useTemporalAttention:
            features, _ = self.temporalAttention(attnOut)
        else:
            features = attnOut.mean(dim=1)
        
        return features


class MultiScaleHybridModel(nn.Module):
    """
    Multi-scale hybrid model with parallel CNN paths
    Captures patterns at different temporal scales
    """
    
    def __init__(
        self,
        inputFeatures: int,
        numClasses: int,
        scales: list = [3, 5, 7],
        lstmHiddenSize: int = 128,
        dropout: float = 0.3
    ):
        """
        Args:
            inputFeatures: Number of input features
            numClasses: Number of output classes
            scales: List of kernel sizes for multi-scale CNN
            lstmHiddenSize: LSTM hidden size
            dropout: Dropout rate
        """
        super().__init__()
        
        # Multi-scale CNN branches
        self.cnnBranches = nn.ModuleList([
            CNNFeatureExtractor(
                inputFeatures=inputFeatures,
                hiddenChannels=[64, 128],
                kernelSize=scale,
                poolingType='max',
                dropoutRate=dropout
            )
            for scale in scales
        ])
        
        # Fusion layer
        fusionInputDim = 128 * len(scales)
        self.fusion = nn.Linear(fusionInputDim, 256)
        
        # BiLSTM
        self.biLstm = LSTMFeatureExtractor(
            inputSize=256,
            hiddenSize=lstmHiddenSize,
            numLayers=2,
            dropout=dropout,
            bidirectional=True
        )
        
        # Attention
        self.attention = AttentionBlock(
            embedDim=lstmHiddenSize * 2,
            numHeads=8,
            dropout=dropout
        )
        
        # Temporal pooling
        self.temporalAttention = TemporalAttention(lstmHiddenSize * 2)
        
        # Classifier
        self.classifier = nn.Sequential(
            nn.Linear(lstmHiddenSize * 2, lstmHiddenSize),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(lstmHiddenSize, numClasses)
        )
        
        logger.info(f"Multi-scale Hybrid Model initialized: scales={scales}")
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """
        Forward pass
        
        Args:
            x: Input tensor (batch, seq_len, input_features)
            
        Returns:
            logits: (batch, num_classes)
        """
        # Process through multi-scale CNN branches
        branchOutputs = []
        for cnnBranch in self.cnnBranches:
            branchOut = cnnBranch(x)
            branchOutputs.append(branchOut)
        
        # Concatenate branch outputs
        multiScale = torch.cat(branchOutputs, dim=-1)
        
        # Fusion
        fused = self.fusion(multiScale)
        
        # BiLSTM
        lstmOut = self.biLstm(fused)
        
        # Attention
        attnOut = self.attention(lstmOut)
        
        # Temporal aggregation
        context, _ = self.temporalAttention(attnOut)
        
        # Classification
        logits = self.classifier(context)
        
        return logits


class DeepHybridModel(nn.Module):
    """
    Deep hybrid model with multiple attention layers
    For complex pattern recognition in encrypted traffic
    """
    
    def __init__(
        self,
        inputFeatures: int,
        numClasses: int,
        cnnChannels: list = [64, 128, 256, 512],
        lstmHiddenSize: int = 256,
        numAttentionLayers: int = 3,
        dropout: float = 0.3
    ):
        """
        Args:
            inputFeatures: Number of input features
            numClasses: Number of output classes
            cnnChannels: CNN channel dimensions
            lstmHiddenSize: LSTM hidden size
            numAttentionLayers: Number of attention layers
            dropout: Dropout rate
        """
        super().__init__()
        
        # Deep CNN
        self.cnn = CNNFeatureExtractor(
            inputFeatures=inputFeatures,
            hiddenChannels=cnnChannels,
            architecture='residual',
            useResidual=True,
            dropoutRate=dropout
        )
        
        # Stacked BiLSTM
        self.biLstm = LSTMFeatureExtractor(
            inputSize=cnnChannels[-1],
            hiddenSize=lstmHiddenSize,
            numLayers=3,
            dropout=dropout,
            bidirectional=True,
            architecture='stacked'
        )
        
        # Multiple attention layers
        self.attentionLayers = nn.ModuleList([
            AttentionBlock(
                embedDim=lstmHiddenSize * 2,
                numHeads=8,
                ffnDim=lstmHiddenSize * 4,
                dropout=dropout
            )
            for _ in range(numAttentionLayers)
        ])
        
        # Global attention pooling
        self.globalAttention = TemporalAttention(lstmHiddenSize * 2)
        
        # Deep classifier
        self.classifier = nn.Sequential(
            nn.Linear(lstmHiddenSize * 2, lstmHiddenSize),
            nn.ReLU(),
            nn.BatchNorm1d(lstmHiddenSize),
            nn.Dropout(dropout),
            nn.Linear(lstmHiddenSize, lstmHiddenSize // 2),
            nn.ReLU(),
            nn.BatchNorm1d(lstmHiddenSize // 2),
            nn.Dropout(dropout),
            nn.Linear(lstmHiddenSize // 2, numClasses)
        )
        
        logger.info(f"Deep Hybrid Model initialized: "
                   f"cnn_depth={len(cnnChannels)}, attention_layers={numAttentionLayers}")
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass"""
        # CNN
        x = self.cnn(x)
        
        # BiLSTM
        x = self.biLstm(x)
        
        # Multiple attention layers
        for attnLayer in self.attentionLayers:
            x = attnLayer(x)
        
        # Global pooling
        x, _ = self.globalAttention(x)
        
        # Classification
        logits = self.classifier(x)
        
        return logits


class LightweightHybridModel(nn.Module):
    """
    Lightweight hybrid model for resource-constrained deployment
    Optimized for speed and efficiency
    """
    
    def __init__(
        self,
        inputFeatures: int,
        numClasses: int,
        hiddenDim: int = 64,
        dropout: float = 0.2
    ):
        """
        Args:
            inputFeatures: Number of input features
            numClasses: Number of output classes
            hiddenDim: Hidden dimension
            dropout: Dropout rate
        """
        super().__init__()
        
        # Lightweight CNN
        self.cnn = CNNFeatureExtractor(
            inputFeatures=inputFeatures,
            hiddenChannels=[hiddenDim, hiddenDim * 2],
            kernelSize=3,
            poolingType='max',
            dropoutRate=dropout
        )
        
        # Single BiLSTM layer
        self.biLstm = LSTMFeatureExtractor(
            inputSize=hiddenDim * 2,
            hiddenSize=hiddenDim,
            numLayers=1,
            dropout=dropout,
            bidirectional=True
        )
        
        # Simple attention
        self.attention = TemporalAttention(hiddenDim * 2)
        
        # Compact classifier
        self.classifier = nn.Sequential(
            nn.Linear(hiddenDim * 2, hiddenDim),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hiddenDim, numClasses)
        )
        
        logger.info(f"Lightweight Hybrid Model initialized: hidden_dim={hiddenDim}")
        
    def forward(self, x: torch.Tensor) -> torch.Tensor:
        """Forward pass"""
        x = self.cnn(x)
        x = self.biLstm(x)
        x, _ = self.attention(x)
        logits = self.classifier(x)
        return logits


class HybridModelFactory:
    """Factory for creating different hybrid model architectures"""
    
    @staticmethod
    def create(
        modelType: str,
        inputFeatures: int,
        numClasses: int,
        **kwargs
    ) -> nn.Module:
        """
        Create hybrid model
        
        Args:
            modelType: Type of model ('standard', 'multi_scale', 'deep', 'lightweight')
            inputFeatures: Number of input features
            numClasses: Number of output classes
            **kwargs: Additional model parameters
            
        Returns:
            Hybrid model
        """
        if modelType == 'standard':
            return HybridCnnBiLstmAttention(
                inputFeatures=inputFeatures,
                numClasses=numClasses,
                **kwargs
            )
        elif modelType == 'multi_scale':
            return MultiScaleHybridModel(
                inputFeatures=inputFeatures,
                numClasses=numClasses,
                **kwargs
            )
        elif modelType == 'deep':
            return DeepHybridModel(
                inputFeatures=inputFeatures,
                numClasses=numClasses,
                **kwargs
            )
        elif modelType == 'lightweight':
            return LightweightHybridModel(
                inputFeatures=inputFeatures,
                numClasses=numClasses,
                **kwargs
            )
        else:
            raise ValueError(f"Unknown model type: {modelType}")
