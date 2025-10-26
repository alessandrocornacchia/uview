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
            rho_t = weights[-1] / np.sum(weights) * (len(weights) + 1) * self.alpha

        # Clamp to [0, 1]
        rho_t = float(np.clip(rho_t, 0.0, 1.0))

        # Update window
        self.window.append(anomaly_score_t)
        return rho_t



class SieveSampler:
    """
    Sieve adaptive sampler based on attention scores and variance change.
    
    Implements equation (4) from the Sieve paper:
    - Calculates var_k (variance of past k scores) and var_{k+1} (variance of k+1 scores)
    - If (var_{k+1} - var_k) > threshold: uses sigmoid function for high probability
    - Else: uses proportional weighting based on score
    
    Parameters
    ----------
    window_size : int
        Number of past scores to keep (k). Default is 50 as per paper.
    threshold : float
        Threshold h for variance difference to trigger sigmoid mode. 
        Default is 0.3 as per paper.
    sampling_budget : int
        Stop sampling if this budget is reached
    """
    
    def __init__(self, window_size: int = 50, threshold: float = 0.3, sampling_budget: float = 0.1):
        self.k = window_size
        self.h = threshold
        self.window = deque(maxlen=self.k)
        self.alpha = sampling_budget
        self.var_diffs = []
    
    def sample(self, attention_score: float) -> float:
        """
        Compute sampling probability for current attention score.
        
        Parameters
        ----------
        attention_score : float
            Current attention score s_{k+1} from RRCF.
        
        Returns
        -------
        probability : float
            Sampling probability f(s_{k+1}) ∈ [0, 1].
        """

            
        # Handle initial case when window is not full
        if len(self.window) == 0:
            self.window.append(attention_score)
            return 1.0  # Always sample first trace
        
        # Calculate variance of past k scores (var_k)
        past_scores = list(self.window)
        var_k = np.var(past_scores, ddof=0)
        
        # Create window with current score (k+1 scores total)
        all_scores = past_scores + [attention_score]
        
        # Calculate variance of all k+1 scores (var_{k+1})
        var_k_plus_1 = np.var(all_scores, ddof=0)
        
        # Calculate mean for potential sigmoid calculation
        mean_scores = np.mean(all_scores)
        
        # Check if variance difference exceeds threshold
        var_diff = var_k_plus_1 - var_k
        self.var_diffs.append(var_diff)
        
        if var_diff > self.h:
            # Sigmoid mode: significant deviation detected
            # f(s_{k+1}) = 1 / (1 + e^{2*W̄ - s_{k+1}})
            # where W̄ is the mean of all k+1 scores
            exponent = 2 * mean_scores - attention_score
            # Clip exponent to avoid numerical overflow
            exponent = np.clip(exponent, -700, 700)
            probability = 1.0 / (1.0 + np.exp(exponent))
        else:
            # Proportional mode: normal case
            # f(s_{k+1}) = s_{k+1} / Σ_{i=1}^{k+1} s_i
            sum_scores = sum(all_scores)
            if sum_scores > 0:
                probability = attention_score / sum_scores * (self.k + 1) * self.alpha
                # probability = attention_score / sum_scores
            else:
                # Edge case: all scores are zero
                probability = 1.0 / len(all_scores)
        
        # Clamp probability to valid range [0, 1]
        probability = float(np.clip(probability, 0.0, 1.0))
        
        # Update window: add current score (oldest removed automatically by deque)
        self.window.append(attention_score)
    
        return probability
    
    def should_sample(self, attention_score: float) -> bool:
        """
        Convenience method: compute probability and make sampling decision.
        
        Parameters
        ----------
        attention_score : float
            Current attention score.
        
        Returns
        -------
        bool
            True if trace should be sampled, False otherwise.
        """
        probability = self.sample(attention_score)
        return np.random.random() < probability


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

class SifterSamplerOriginal:
    """
    Original Sifter adaptive sampler implementation with alpha correction.

    Computes sampling probability with an alpha correction factor that adjusts
    based on the difference between ideal and actual number of samples:
        α_t = 2^(sampled_ideal - sampled_actual)
        w_i = loss_i - min(losses)
        ρ_t = (w_t / sum(w_i)) * window_size * base_prob * α_t

    Parameters
    ----------
    window_size : int
        Number of past scores to keep.
    samp_prob : float
        Base sampling probability (target sampling rate).
    use_alpha : bool
        If True, applies alpha correction to maintain desired sampling rate.
    """

    def __init__(self, window_size: int = 100, samp_prob: float = 0.1, use_alpha: bool = True):
        self.window_size = window_size
        self.samp_prob = samp_prob
        self.use_alpha = use_alpha
        self.window = deque(maxlen=window_size)
        self.idx = 0
        self.sampled_count = 0

    def sample(self, anomaly_score_t: float) -> float:
        """
        Process a new anomaly score and compute adaptive sampling probability.

        Parameters
        ----------
        anomaly_score_t : float
            Current anomaly score (loss) at time t.

        Returns
        -------
        rho_t : float
            Sampling probability for the current score.
        """
        # Add to window
        if len(self.window) == self.window_size:
            self.window.popleft()
        self.window.append(anomaly_score_t)

        # First sample doesn't get a probability
        if self.idx == 0:
            self.idx += 1
            return 0.0

        # Calculate alpha correction factor
        sampled_ideal = self.idx * self.samp_prob
        sampled_actual = self.sampled_count
        alpha = (2 ** (sampled_ideal - sampled_actual)) if self.use_alpha else 1.0

        # Calculate sampling probability
        min_loss = np.min(self.window)
        sum_weights = sum(l - min_loss for l in self.window)
        
        if sum_weights == 0:
            rho_t = 0.0
        else:
            rho_t = ((anomaly_score_t - min_loss) / sum_weights) * len(self.window) * self.samp_prob * alpha

        # Clamp to [0, 1]
        rho_t = float(np.clip(rho_t, 0.0, 1.0))

        # Update counter (simulate sampling decision for alpha correction)
        if np.random.random() < rho_t:
            self.sampled_count += 1

        self.idx += 1
        return rho_t

    def reset(self):
        """Reset the sampler state."""
        self.window.clear()
        self.idx = 0
        self.sampled_count = 0
