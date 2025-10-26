"""
Anomaly classification based on FD sketch with adaptive score normalization
using a sliding window approach.
"""

import numpy as np
from numpy.linalg import svd, norm
import random
from collections import deque
from fdsketch.utils.syntheticDataMaker import SyntheticDataMaker

''' update storing entire history '''
class GlobalUpdate:
    def __init__(self) -> None:
        self.Nt = []

    def append(self, y):
        self.Nt.append(y)

    # return updated set of first k-left singular values
    def get_reconstruction_basis(self):
        [_,_,Vt] = svd(self.Nt, full_matrices=False)
        return Vt


class AnomalyClassifier:

    def __init__(self, k, sketch=GlobalUpdate, init_model=False, 
                 normalize_scores=False, window_size=500, robust_norm=False, **kwargs):
        """
        Args:
            k: Number of principal components
            sketch: Sketch/update method class
            init_model: Initialize with synthetic data
            normalize_scores: Enable adaptive score normalization on sliding window
            window_size: Size of sliding window for normalization
            robust_norm: Use robust statistics (median/MAD) instead of mean/std
            **kwargs: Additional arguments for sketch and initialization
        """
        self.k = k
        self.model = sketch(**kwargs)
        self.Utk = None
        self.UtkT = None
        
        # Score normalization setup
        self.normalize_scores = normalize_scores
        self.normalizer = ScoreNormalizer(
            window_size=window_size,
            robust=robust_norm
        ) if normalize_scores else None

        # Initialize with synthetic data if requested
        if init_model:
            n = kwargs.get('n', 10)      # number of samples for the random initialization
            m = kwargs.get('m', 10)       # feature size
            signal_dimension = kwargs.get('k', 5)  # signal dimension

            self._init_model(n, m, signal_dimension)
                
    
    def _init_model(self, n, m, k):
        # Generate synthetic data to initialize the model with a subspace representation
        dataMaker = SyntheticDataMaker()
        dataMaker.initBeforeMake(
            m,
            signal_dimension=k,
            signal_to_noise_ratio=10.0
        )
        
        # Generate training data and fit the model
        train_data = dataMaker.makeMatrix(n)
        self.fit(train_data)
    
    
    def classify(self, y, th=0, eta=0):
        """
        Classify input vector y either as anomalous or non-anomalous
        
        Args:
            y: input column vector
            th: classification threshold, anomaly when above
            eta: probability of updating even when anomalous
            
        Returns:
            tuple: (is_anomaly, score, score_vec)
                - is_anomaly: boolean indicating if sample is anomalous
                - score: anomaly score (normalized if enabled)
                - score_vec: reconstruction error vector
        """
        # normalize input vector
        norm_ = norm(y)
        yn = y/norm_ if norm_ else y
        
        # optimal least-squares solution
        xi = yn @ self.Utk 
        
        # get anomaly score (objective value at the solution)
        score_vec = yn - xi @ self.UtkT
        raw_score = norm(score_vec)
        
        # update left-singular values (use only non-anomalous data)
        if raw_score <= th or random.random() < eta:
            self.__update__(yn)
        
        # Apply adaptive normalization if enabled
        if self.normalize_scores:
            normalized_score = self.normalizer.normalize(raw_score)
            score = normalized_score
            
            # During warm-up, don't make anomaly decisions
            if not self.normalizer.is_warmed_up():
                self.__update__(yn)
                return (False, score, score_vec)
        else:
            score = raw_score
        
        
        # binary classification
        return (score > th, score, score_vec)

    def __update__(self, yn):
        """Update model with new sample"""
        self.model.append(yn)
        Vt = self.model.get_reconstruction_basis()
        # take first k rows (store both for performance)
        self.Utk = Vt[:self.k, :].T
        self.UtkT = Vt[:self.k, :]

    def fit(self, Y): 
        """Derive initial reconstruction basis Uk from a set of non-anomalous samples"""
        # obtain initial matrix of singular values, expects numpy array
        for y in Y:
            norm_ = norm(y)
            yn = y/norm_ if norm_ else y
            self.__update__(yn)
    
    def reset_normalizer(self):
        """Reset the score normalizer (useful for starting a new session)"""
        if self.normalizer:
            self.normalizer.reset()