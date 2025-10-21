from collections import deque
import numpy as np

class SifterSampler:
    """
    Adaptive sampler based on relative anomaly scores over a sliding window.

    For each new anomaly score s_t, computes a normalized sampling probability ρ_t
    relative to the last k scores (plus the current one):
        w_i = loss_i - min(losses)
        ρ_t = (w_t / sum(w_i)) * (k + 1) * α
    If all losses are equal, sampling is uniform with probability α.

    Parameters
    ----------
    window_size : int
        Number of past scores to keep (k).
    alpha : float
        Base sampling rate (scaling factor, e.g. 0.1).
    """

    def __init__(self, window_size: int = 100, alpha: float = 0.1):
        self.k = window_size
        self.alpha = alpha
        self.window = deque(maxlen=self.k)

    def sample(self, anomaly_score_t: float) -> float:
        """
        Process a new anomaly score and compute adaptive sampling probability ρ_t.

        Parameters
        ----------
        anomaly_score_t : float
            Current anomaly score (loss) at time t.

        Returns
        -------
        rho_t : float
            Sampling probability for the current score.
        """
        # Gather current + recent scores
        recent_scores = list(self.window) + [anomaly_score_t]
        min_loss = min(recent_scores)
        weights = np.array(recent_scores) - min_loss

        # If all weights are zero (all scores identical), sample uniformly
        if np.all(weights == 0):
            rho_t = self.alpha
        else:
            rho_t = (weights[-1] / np.sum(weights)) * (len(weights)) * self.alpha

        # Clamp to [0, 1]
        rho_t = float(np.clip(rho_t, 0.0, 1.0))

        # Update window
        self.window.append(anomaly_score_t)
        return rho_t






class ZNormalizer:
    """
    Adaptive normalization of anomaly scores using a sliding window.
    Computes z-scores based on recent score distribution to handle drift.
    """
    
    def __init__(self, window_size=500, epsilon=1e-8, robust=False):
        """
        Args:
            window_size: Number of recent scores to maintain
            epsilon: Small constant to avoid division by zero
            robust: If True, use median/MAD instead of mean/std
        """
        self.window_size = window_size
        self.epsilon = epsilon
        self.robust = robust
        self.score_window = deque(maxlen=window_size)
        
    def normalize(self, score):
        """
        Normalize the current score based on recent score history.
        
        Args:
            score: Current raw anomaly score
            
        Returns:
            normalized_score: Z-score normalized value
        """
        # During warm-up period, return raw score
        if len(self.score_window) < 2:
            self.score_window.append(score)
            return 0.0  # Return neutral score during warm-up
        
        # Compute statistics from window (excluding current sample)
        window_array = np.array(self.score_window)
        
        if self.robust:
            # Robust statistics using median and MAD
            mu = np.median(window_array)
            sigma = np.median(np.abs(window_array - mu)) * 1.4826  # MAD to std conversion
        else:
            # Standard mean and std
            mu = np.mean(window_array)
            sigma = np.std(window_array)
        
        # Add current score to window after computing statistics
        self.score_window.append(score)
        
        # Compute normalized score
        normalized_score = (score - mu) / (sigma + self.epsilon)
        
        return normalized_score
    
    def is_warmed_up(self):
        """Check if the normalizer has collected enough samples."""
        return len(self.score_window) >= min(self.window_size, 10)
    
    def reset(self):
        """Clear the score history."""
        self.score_window.clear()
