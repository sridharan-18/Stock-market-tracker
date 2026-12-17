"""
Advanced Stock Risk Score Engine
Comprehensive risk analysis for individual stocks and portfolios
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any
from datetime import datetime, timedelta


class RiskEngine:
    """Advanced risk analysis engine for stocks and portfolios"""
    
    def __init__(self):
        self.risk_weights = {
            'volatility': 0.25,
            'drawdown': 0.25,
            'liquidity': 0.15,
            'market_beta': 0.15,
            'concentration': 0.10,
            'momentum': 0.10
        }
    
    def calculate_stock_risk_score(self, data: pd.DataFrame, volume_data: pd.Series = None) -> Dict[str, Any]:
        """
        Calculate comprehensive risk score for a single stock
        
        Args:
            data: DataFrame with OHLCV data
            volume_data: Series with volume data (optional)
            
        Returns:
            Dictionary with all risk metrics and overall score
        """
        if data.empty or len(data) < 20:
            return {'error': 'Insufficient data for risk analysis'}
        
        # Calculate individual risk components
        volatility_risk = self._calculate_volatility_risk(data)
        drawdown_risk = self._calculate_drawdown_risk(data)
        liquidity_risk = self._calculate_liquidity_risk(data, volume_data)
        market_risk = self._calculate_market_risk(data)
        momentum_risk = self._calculate_momentum_risk(data)
        
        # Calculate overall risk score (0-100, higher = riskier)
        overall_score = (
            volatility_risk['score'] * self.risk_weights['volatility'] +
            drawdown_risk['score'] * self.risk_weights['drawdown'] +
            liquidity_risk['score'] * self.risk_weights['liquidity'] +
            market_risk['score'] * self.risk_weights['market_beta'] +
            momentum_risk['score'] * self.risk_weights['momentum']
        )
        
        # Determine risk category
        risk_category = self._get_risk_category(overall_score)
        
        # Generate recommendations
        recommendations = self._generate_risk_recommendations(
            overall_score, risk_category, volatility_risk, drawdown_risk
        )
        
        return {
            'overall_score': round(overall_score, 2),
            'risk_category': risk_category,
            'risk_level': self._get_risk_level_text(risk_category),
            'components': {
                'volatility': volatility_risk,
                'drawdown': drawdown_risk,
                'liquidity': liquidity_risk,
                'market': market_risk,
                'momentum': momentum_risk
            },
            'recommendations': recommendations,
            'calculated_at': datetime.now().isoformat()
        }
    
    def calculate_portfolio_risk_score(self, portfolio_data: Dict[str, pd.DataFrame], 
                                       holdings: Dict[str, float]) -> Dict[str, Any]:
        """
        Calculate comprehensive risk score for a portfolio
        
        Args:
            portfolio_data: Dictionary of symbol -> DataFrame with OHLCV data
            holdings: Dictionary of symbol -> number of shares held
            
        Returns:
            Dictionary with portfolio risk metrics
        """
        if not portfolio_data or not holdings:
            return {'error': 'No portfolio data provided'}
        
        # Calculate individual stock risks
        stock_risks = {}
        for symbol, data in portfolio_data.items():
            if symbol in holdings and not data.empty:
                stock_risks[symbol] = self.calculate_stock_risk_score(data)
        
        if not stock_risks:
            return {'error': 'No valid stock data for risk analysis'}
        
        # Calculate portfolio-level metrics
        volatility_risk = self._calculate_portfolio_volatility_risk(portfolio_data, holdings)
        drawdown_risk = self._calculate_portfolio_drawdown_risk(portfolio_data, holdings)
        concentration_risk = self._calculate_concentration_risk(holdings)
        correlation_risk = self._calculate_correlation_risk(portfolio_data)
        
        # Calculate overall portfolio risk score
        overall_score = (
            volatility_risk['score'] * self.risk_weights['volatility'] +
            drawdown_risk['score'] * self.risk_weights['drawdown'] +
            concentration_risk['score'] * self.risk_weights['concentration'] +
            correlation_risk['score'] * 0.15  # Weight for correlation
        )
        
        # Determine risk category
        risk_category = self._get_risk_category(overall_score)
        
        # Generate portfolio-specific recommendations
        recommendations = self._generate_portfolio_recommendations(
            overall_score, risk_category, concentration_risk, correlation_risk
        )
        
        return {
            'overall_score': round(overall_score, 2),
            'risk_category': risk_category,
            'risk_level': self._get_risk_level_text(risk_category),
            'components': {
                'volatility': volatility_risk,
                'drawdown': drawdown_risk,
                'concentration': concentration_risk,
                'correlation': correlation_risk
            },
            'stock_risks': stock_risks,
            'recommendations': recommendations,
            'calculated_at': datetime.now().isoformat()
        }
    
    def _calculate_volatility_risk(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Calculate volatility-based risk (0-100)"""
        returns = data['Close'].pct_change().dropna()
        
        if len(returns) < 2:
            return {'score': 50, 'details': 'Insufficient data'}
        
        # Annualized volatility
        volatility = returns.std() * np.sqrt(252)
        
        # Risk score based on volatility (higher volatility = higher risk)
        # 15% annual vol = 50 score (moderate risk)
        vol_score = min(100, (volatility / 0.30) * 100)
        
        # Historical volatility percentile
        hist_vol_20d = returns.rolling(20).std().mean() * np.sqrt(252)
        hist_vol_60d = returns.rolling(60).std().mean() * np.sqrt(252)
        
        return {
            'score': round(vol_score, 2),
            'volatility': round(volatility * 100, 2),
            'volatility_20d': round(hist_vol_20d * 100, 2),
            'volatility_60d': round(hist_vol_60d * 100, 2),
            'interpretation': self._interpret_volatility(volatility)
        }
    
    def _calculate_drawdown_risk(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Calculate drawdown-based risk (0-100)"""
        prices = data['Close']
        
        # Calculate running maximum
        running_max = prices.expanding().max()
        
        # Calculate drawdown
        drawdown = (prices - running_max) / running_max * 100
        
        # Maximum drawdown
        max_drawdown = drawdown.min()
        
        # Average drawdown
        avg_drawdown = drawdown[drawdown < 0].mean() if len(drawdown[drawdown < 0]) > 0 else 0
        
        # Drawdown duration (in days)
        drawdown_periods = self._calculate_drawdown_duration(drawdown)
        
        # Risk score based on max drawdown
        # 20% max drawdown = 50 score
        dd_score = min(100, abs(max_drawdown) / 0.40 * 100)
        
        return {
            'score': round(dd_score, 2),
            'max_drawdown': round(max_drawdown, 2),
            'avg_drawdown': round(avg_drawdown, 2),
            'drawdown_duration': drawdown_periods,
            'interpretation': self._interpret_drawdown(max_drawdown)
        }
    
    def _calculate_drawdown_duration(self, drawdown: pd.Series) -> Dict[str, int]:
        """Calculate drawdown duration statistics"""
        in_drawdown = drawdown < 0
        
        if not in_drawdown.any():
            return {'max_days': 0, 'avg_days': 0, 'current_days': 0}
        
        # Calculate drawdown periods
        drawdown_periods = []
        current_period = 0
        
        for is_dd in in_drawdown:
            if is_dd:
                current_period += 1
            else:
                if current_period > 0:
                    drawdown_periods.append(current_period)
                current_period = 0
        
        if current_period > 0:
            drawdown_periods.append(current_period)
        
        if not drawdown_periods:
            return {'max_days': 0, 'avg_days': 0, 'current_days': 0}
        
        return {
            'max_days': max(drawdown_periods),
            'avg_days': int(np.mean(drawdown_periods)),
            'current_days': current_period
        }
    
    def _calculate_liquidity_risk(self, data: pd.DataFrame, volume_data: pd.Series = None) -> Dict[str, Any]:
        """Calculate liquidity-based risk (0-100)"""
        if volume_data is None and 'Volume' in data.columns:
            volume_data = data['Volume']
        
        if volume_data is None or volume_data.empty:
            return {'score': 50, 'details': 'No volume data available'}
        
        # Average daily volume
        avg_volume = volume_data.mean()
        
        # Volume volatility
        volume_std = volume_data.std()
        volume_cv = (volume_std / avg_volume) if avg_volume > 0 else 0
        
        # Recent volume trend
        recent_volume = volume_data.tail(5).mean()
        volume_trend = (recent_volume - avg_volume) / avg_volume if avg_volume > 0 else 0
        
        # Risk score (lower volume = higher risk)
        # Assume 1M shares/day as baseline
        liquidity_score = max(0, 100 - (avg_volume / 1000000) * 50)
        
        # Adjust for volume volatility
        liquidity_score = min(100, liquidity_score + volume_cv * 20)
        
        return {
            'score': round(liquidity_score, 2),
            'avg_volume': round(avg_volume, 2),
            'volume_cv': round(volume_cv, 2),
            'volume_trend': round(volume_trend * 100, 2),
            'interpretation': self._interpret_liquidity(avg_volume)
        }
    
    def _calculate_market_risk(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Calculate market-related risk (beta, correlation)"""
        returns = data['Close'].pct_change().dropna()
        
        if len(returns) < 20:
            return {'score': 50, 'details': 'Insufficient data'}
        
        # Calculate beta (relative to market - using S&P 500 approximation)
        # For simplicity, we'll use rolling volatility as proxy
        rolling_vol = returns.rolling(20).std()
        recent_vol = rolling_vol.tail(5).mean()
        avg_vol = rolling_vol.mean()
        
        # Risk score based on volatility relative to average
        market_score = min(100, (recent_vol / avg_vol) * 50 if avg_vol > 0 else 50)
        
        return {
            'score': round(market_score, 2),
            'beta_proxy': round(recent_vol / avg_vol, 2) if avg_vol > 0 else 1.0,
            'interpretation': self._interpret_market_risk(market_score)
        }
    
    def _calculate_momentum_risk(self, data: pd.DataFrame) -> Dict[str, Any]:
        """Calculate momentum-based risk"""
        returns = data['Close'].pct_change().dropna()
        
        if len(returns) < 20:
            return {'score': 50, 'details': 'Insufficient data'}
        
        # Calculate momentum indicators
        mom_5d = returns.tail(5).sum()
        mom_20d = returns.tail(20).sum()
        mom_60d = returns.tail(60).sum() if len(returns) >= 60 else returns.sum()
        
        # Risk score based on momentum (negative momentum = higher risk)
        # Use 20-day momentum as primary
        momentum_score = 50 - (mom_20d * 100)
        momentum_score = max(0, min(100, momentum_score))
        
        return {
            'score': round(momentum_score, 2),
            'momentum_5d': round(mom_5d * 100, 2),
            'momentum_20d': round(mom_20d * 100, 2),
            'momentum_60d': round(mom_60d * 100, 2),
            'interpretation': self._interpret_momentum(mom_20d)
        }
    
    def _calculate_portfolio_volatility_risk(self, portfolio_data: Dict[str, pd.DataFrame], 
                                          holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate portfolio volatility risk"""
        returns_dict = {}
        weights = {}
        
        total_value = 0
        for symbol, data in portfolio_data.items():
            if symbol in holdings and not data.empty and len(data) > 20:
                price = data['Close'].iloc[-1]
                value = holdings[symbol] * price
                total_value += value
                weights[symbol] = value
        
        if total_value == 0:
            return {'score': 50, 'details': 'No portfolio value'}
        
        # Normalize weights
        for symbol in weights:
            weights[symbol] /= total_value
        
        # Calculate returns for each stock
        for symbol, data in portfolio_data.items():
            if symbol in weights and not data.empty:
                returns_dict[symbol] = data['Close'].pct_change().dropna()
        
        if not returns_dict:
            return {'score': 50, 'details': 'No returns data'}
        
        # Calculate portfolio returns
        min_length = min(len(r) for r in returns_dict.values())
        portfolio_returns = pd.Series(0.0, index=returns_dict[list(returns_dict.keys())[0]].tail(min_length).index)
        
        for symbol, returns in returns_dict.items():
            portfolio_returns += returns.tail(min_length) * weights[symbol]
        
        # Calculate portfolio volatility
        portfolio_vol = portfolio_returns.std() * np.sqrt(252)
        
        # Risk score
        vol_score = min(100, (portfolio_vol / 0.25) * 100)
        
        return {
            'score': round(vol_score, 2),
            'portfolio_volatility': round(portfolio_vol * 100, 2),
            'weights': {k: round(v, 4) for k, v in weights.items()},
            'interpretation': self._interpret_volatility(portfolio_vol)
        }
    
    def _calculate_portfolio_drawdown_risk(self, portfolio_data: Dict[str, pd.DataFrame],
                                          holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate portfolio drawdown risk"""
        # Calculate portfolio value over time
        portfolio_values = []
        
        for symbol, data in portfolio_data.items():
            if symbol in holdings and not data.empty:
                portfolio_values.append(data['Close'] * holdings[symbol])
        
        if not portfolio_values:
            return {'score': 50, 'details': 'No portfolio data'}
        
        # Sum portfolio values
        portfolio_df = pd.concat(portfolio_values, axis=1)
        portfolio_total = portfolio_df.sum(axis=1)
        
        # Calculate drawdown
        running_max = portfolio_total.expanding().max()
        drawdown = (portfolio_total - running_max) / running_max * 100
        max_drawdown = drawdown.min()
        
        # Risk score
        dd_score = min(100, abs(max_drawdown) / 0.35 * 100)
        
        return {
            'score': round(dd_score, 2),
            'max_drawdown': round(max_drawdown, 2),
            'interpretation': self._interpret_drawdown(max_drawdown)
        }
    
    def _calculate_concentration_risk(self, holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate concentration risk"""
        if not holdings:
            return {'score': 50, 'details': 'No holdings'}
        
        # Calculate Herfindahl-Hirschman Index (HHI)
        total_shares = sum(holdings.values())
        if total_shares == 0:
            return {'score': 50, 'details': 'No shares'}
        
        weights = [shares / total_shares for shares in holdings.values()]
        hhi = sum(w ** 2 for w in weights)
        
        # Risk score based on HHI (0.01 = diversified, 1.0 = concentrated)
        concentration_score = hhi * 100
        
        return {
            'score': round(concentration_score, 2),
            'hhi': round(hhi, 4),
            'num_holdings': len(holdings),
            'weights': {k: round(v / total_shares * 100, 2) for k, v in holdings.items()},
            'interpretation': self._interpret_concentration(hhi)
        }
    
    def _calculate_correlation_risk(self, portfolio_data: Dict[str, pd.DataFrame]) -> Dict[str, Any]:
        """Calculate correlation risk (diversification benefit)"""
        returns_dict = {}
        
        for symbol, data in portfolio_data.items():
            if not data.empty and len(data) > 20:
                returns_dict[symbol] = data['Close'].pct_change().dropna()
        
        if len(returns_dict) < 2:
            return {'score': 50, 'details': 'Need at least 2 stocks'}
        
        # Align returns
        min_length = min(len(r) for r in returns_dict.values())
        aligned_returns = {k: v.tail(min_length) for k, v in returns_dict.items()}
        
        # Calculate correlation matrix
        returns_df = pd.DataFrame(aligned_returns)
        corr_matrix = returns_df.corr()
        
        # Average correlation (excluding diagonal)
        upper_triangle = corr_matrix.where(np.triu(np.ones(corr_matrix.shape), k=1).astype(bool))
        avg_correlation = upper_triangle.stack().mean()
        
        # Risk score (higher correlation = higher risk, less diversification)
        correlation_score = avg_correlation * 100
        
        return {
            'score': round(correlation_score, 2),
            'avg_correlation': round(avg_correlation, 3),
            'correlation_matrix': corr_matrix.round(3).to_dict(),
            'interpretation': self._interpret_correlation(avg_correlation)
        }
    
    def _get_risk_category(self, score: float) -> str:
        """Get risk category from score"""
        if score < 20:
            return 'low'
        elif score < 40:
            return 'moderate'
        elif score < 60:
            return 'medium'
        elif score < 80:
            return 'high'
        else:
            return 'extreme'
    
    def _get_risk_level_text(self, category: str) -> str:
        """Get human-readable risk level"""
        levels = {
            'low': 'Low Risk - Conservative',
            'moderate': 'Moderate Risk - Balanced',
            'medium': 'Medium Risk - Growth',
            'high': 'High Risk - Aggressive',
            'extreme': 'Extreme Risk - Speculative'
        }
        return levels.get(category, 'Unknown')
    
    def _interpret_volatility(self, volatility: float) -> str:
        """Interpret volatility level"""
        if volatility < 0.15:
            return "Low volatility - Stable stock"
        elif volatility < 0.25:
            return "Moderate volatility - Normal market behavior"
        elif volatility < 0.40:
            return "High volatility - Elevated risk"
        else:
            return "Very high volatility - Significant risk"
    
    def _interpret_drawdown(self, drawdown: float) -> str:
        """Interpret drawdown level"""
        if drawdown > -10:
            return "Minor drawdown - Normal fluctuations"
        elif drawdown > -20:
            return "Moderate drawdown - Noticeable decline"
        elif drawdown > -35:
            return "Significant drawdown - Major decline"
        else:
            return "Severe drawdown - Critical decline"
    
    def _interpret_liquidity(self, volume: float) -> str:
        """Interpret liquidity level"""
        if volume > 10000000:
            return "High liquidity - Easy to trade"
        elif volume > 1000000:
            return "Moderate liquidity - Reasonable trading"
        elif volume > 100000:
            return "Low liquidity - May impact trades"
        else:
            return "Very low liquidity - Trading constraints"
    
    def _interpret_market_risk(self, score: float) -> str:
        """Interpret market risk"""
        if score < 40:
            return "Low market sensitivity"
        elif score < 60:
            return "Moderate market sensitivity"
        else:
            return "High market sensitivity"
    
    def _interpret_momentum(self, momentum: float) -> str:
        """Interpret momentum"""
        if momentum > 0.05:
            return "Strong positive momentum"
        elif momentum > 0:
            return "Positive momentum"
        elif momentum > -0.05:
            return "Weak negative momentum"
        else:
            return "Strong negative momentum"
    
    def _interpret_concentration(self, hhi: float) -> str:
        """Interpret concentration"""
        if hhi < 0.1:
            return "Well-diversified portfolio"
        elif hhi < 0.25:
            return "Moderately diversified"
        elif hhi < 0.5:
            return "Somewhat concentrated"
        else:
            return "Highly concentrated"
    
    def _interpret_correlation(self, correlation: float) -> str:
        """Interpret correlation"""
        if correlation < 0.3:
            return "Low correlation - Good diversification"
        elif correlation < 0.6:
            return "Moderate correlation - Some diversification"
        else:
            return "High correlation - Limited diversification"
    
    def _generate_risk_recommendations(self, overall_score: float, risk_category: str,
                                       volatility_risk: Dict, drawdown_risk: Dict) -> List[str]:
        """Generate risk-based recommendations"""
        recommendations = []
        
        if risk_category == 'low':
            recommendations.append("Low risk profile suitable for conservative investors")
            recommendations.append("Consider position sizing for long-term growth")
        elif risk_category == 'moderate':
            recommendations.append("Moderate risk suitable for balanced portfolios")
            recommendations.append("Monitor volatility for potential adjustments")
        elif risk_category == 'medium':
            recommendations.append("Medium risk - ensure proper diversification")
            recommendations.append("Consider stop-loss strategies to limit downside")
        elif risk_category == 'high':
            recommendations.append("High risk - use smaller position sizes")
            recommendations.append("Implement strict risk management rules")
            recommendations.append("Monitor closely for exit opportunities")
        else:  # extreme
            recommendations.append("Extreme risk - only for speculative allocation")
            recommendations.append("Limit position to small percentage of portfolio")
            recommendations.append("Set tight stop-losses")
        
        # Specific recommendations based on components
        if volatility_risk.get('score', 0) > 70:
            recommendations.append("High volatility - consider hedging strategies")
        
        if drawdown_risk.get('max_drawdown', 0) < -30:
            recommendations.append("Significant drawdown history - assess recovery potential")
        
        return recommendations
    
    def _generate_portfolio_recommendations(self, overall_score: float, risk_category: str,
                                         concentration_risk: Dict, correlation_risk: Dict) -> List[str]:
        """Generate portfolio-specific recommendations"""
        recommendations = []
        
        if concentration_risk.get('score', 0) > 50:
            recommendations.append("Consider diversifying to reduce concentration risk")
            recommendations.append("Limit single-stock exposure to 10-15% of portfolio")
        
        if correlation_risk.get('avg_correlation', 0) > 0.7:
            recommendations.append("High correlation - add uncorrelated assets for diversification")
            recommendations.append("Consider adding defensive assets (bonds, gold)")
        
        if overall_score > 60:
            recommendations.append("Portfolio risk is elevated - review position sizes")
            recommendations.append("Consider rebalancing to target allocation")
        
        if risk_category in ['high', 'extreme']:
            recommendations.append("High portfolio risk - implement risk management")
            recommendations.append("Set maximum drawdown limits")
        
        return recommendations


# Global risk engine instance
risk_engine = RiskEngine()