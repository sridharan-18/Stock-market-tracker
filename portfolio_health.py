"""
Portfolio Health Dashboard
Comprehensive portfolio health analysis and visualization
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Any
from datetime import datetime, timedelta


class PortfolioHealth:
    """Portfolio health analysis engine"""
    
    def __init__(self):
        self.health_weights = {
            'performance': 0.30,
            'diversification': 0.25,
            'risk_adjusted_return': 0.20,
            'liquidity': 0.15,
            'volatility': 0.10
        }
    
    def calculate_portfolio_health(self, portfolio_data: Dict[str, pd.DataFrame], 
                                   holdings: Dict[str, float]) -> Dict[str, Any]:
        """
        Calculate comprehensive portfolio health score
        
        Args:
            portfolio_data: Dictionary of symbol -> DataFrame with OHLCV data
            holdings: Dictionary of symbol -> number of shares held
            
        Returns:
            Dictionary with health metrics and overall score
        """
        if not portfolio_data or not holdings:
            return {'error': 'No portfolio data provided'}
        
        # Calculate individual health components
        performance_health = self._calculate_performance_health(portfolio_data, holdings)
        diversification_health = self._calculate_diversification_health(portfolio_data, holdings)
        risk_adjusted_health = self._calculate_risk_adjusted_health(portfolio_data, holdings)
        liquidity_health = self._calculate_liquidity_health(portfolio_data, holdings)
        volatility_health = self._calculate_volatility_health(portfolio_data, holdings)
        
        # Calculate overall health score (0-100, higher = healthier)
        overall_score = (
            performance_health['score'] * self.health_weights['performance'] +
            diversification_health['score'] * self.health_weights['diversification'] +
            risk_adjusted_health['score'] * self.health_weights['risk_adjusted_return'] +
            liquidity_health['score'] * self.health_weights['liquidity'] +
            volatility_health['score'] * self.health_weights['volatility']
        )
        
        # Determine health category
        health_category = self._get_health_category(overall_score)
        
        # Generate health recommendations
        recommendations = self._generate_health_recommendations(
            overall_score, health_category, performance_health, diversification_health
        )
        
        return {
            'overall_score': round(overall_score, 2),
            'health_category': health_category,
            'health_level': self._get_health_level_text(health_category),
            'components': {
                'performance': performance_health,
                'diversification': diversification_health,
                'risk_adjusted': risk_adjusted_health,
                'liquidity': liquidity_health,
                'volatility': volatility_health
            },
            'asset_allocation': self._calculate_asset_allocation(holdings),
            'recommendations': recommendations,
            'calculated_at': datetime.now().isoformat()
        }
    
    def _calculate_performance_health(self, portfolio_data: Dict[str, pd.DataFrame], 
                                     holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate performance-based health (0-100)"""
        # Calculate portfolio returns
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
        
        # Calculate performance metrics
        total_return = (portfolio_returns.iloc[-1] / portfolio_returns.iloc[0] - 1) if len(portfolio_returns) > 1 else 0
        annualized_return = portfolio_returns.mean() * 252 if len(portfolio_returns) > 0 else 0
        
        # Benchmark comparison (assume 10% annual return as benchmark)
        benchmark_return = 0.10
        excess_return = annualized_return - benchmark_return
        
        # Health score based on performance
        # 10% annual return = 50 score (neutral)
        perf_score = 50 + (excess_return * 200)
        perf_score = max(0, min(100, perf_score))
        
        return {
            'score': round(perf_score, 2),
            'total_return': round(total_return * 100, 2),
            'annualized_return': round(annualized_return * 100, 2),
            'excess_return': round(excess_return * 100, 2),
            'interpretation': self._interpret_performance(annualized_return)
        }
    
    def _calculate_diversification_health(self, portfolio_data: Dict[str, pd.DataFrame],
                                          holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate diversification-based health (0-100)"""
        if not holdings:
            return {'score': 50, 'details': 'No holdings'}
        
        # Calculate weights
        total_value = 0
        for symbol, data in portfolio_data.items():
            if symbol in holdings and not data.empty:
                price = data['Close'].iloc[-1]
                value = holdings[symbol] * price
                total_value += value
        
        if total_value == 0:
            return {'score': 50, 'details': 'No portfolio value'}
        
        weights = [holdings[symbol] * data['Close'].iloc[-1] / total_value 
                   for symbol, data in portfolio_data.items() 
                   if symbol in holdings and not data.empty]
        
        # Calculate Herfindahl-Hirschman Index (HHI)
        hhi = sum(w ** 2 for w in weights)
        
        # Health score based on diversification (lower HHI = better diversification)
        # HHI of 0.10 = 90 score (well-diversified)
        div_score = 100 - (hhi * 100)
        div_score = max(0, min(100, div_score))
        
        # Number of holdings bonus
        num_holdings = len(holdings)
        holdings_bonus = min(10, num_holdings) * 2
        div_score = min(100, div_score + holdings_bonus)
        
        return {
            'score': round(div_score, 2),
            'hhi': round(hhi, 4),
            'num_holdings': num_holdings,
            'weights': {k: round(v, 4) for k, v in zip(holdings.keys(), weights)},
            'interpretation': self._interpret_diversification(hhi, num_holdings)
        }
    
    def _calculate_risk_adjusted_health(self, portfolio_data: Dict[str, pd.DataFrame],
                                       holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate risk-adjusted return health (0-100)"""
        # Calculate portfolio returns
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
        
        # Calculate Sharpe Ratio (assume 2% risk-free rate)
        risk_free_rate = 0.02
        annualized_return = portfolio_returns.mean() * 252
        annualized_vol = portfolio_returns.std() * np.sqrt(252)
        
        if annualized_vol > 0:
            sharpe_ratio = (annualized_return - risk_free_rate) / annualized_vol
        else:
            sharpe_ratio = 0
        
        # Health score based on Sharpe Ratio
        # Sharpe of 1.0 = 75 score (good risk-adjusted return)
        sharpe_score = 50 + (sharpe_ratio * 25)
        sharpe_score = max(0, min(100, sharpe_score))
        
        return {
            'score': round(sharpe_score, 2),
            'sharpe_ratio': round(sharpe_ratio, 2),
            'annualized_return': round(annualized_return * 100, 2),
            'annualized_volatility': round(annualized_vol * 100, 2),
            'interpretation': self._interpret_sharpe(sharpe_ratio)
        }
    
    def _calculate_liquidity_health(self, portfolio_data: Dict[str, pd.DataFrame],
                                  holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate liquidity-based health (0-100)"""
        total_volume = 0
        volume_count = 0
        
        for symbol, data in portfolio_data.items():
            if symbol in holdings and not data.empty and 'Volume' in data.columns:
                avg_volume = data['Volume'].mean()
                if avg_volume > 0:
                    total_volume += avg_volume
                    volume_count += 1
        
        if volume_count == 0:
            return {'score': 50, 'details': 'No volume data'}
        
        avg_portfolio_volume = total_volume / volume_count
        
        # Health score based on liquidity
        # 1M avg volume = 70 score (moderate liquidity)
        liquidity_score = 50 + (avg_portfolio_volume / 1000000) * 20
        liquidity_score = max(0, min(100, liquidity_score))
        
        return {
            'score': round(liquidity_score, 2),
            'avg_volume': round(avg_portfolio_volume, 2),
            'num_stocks_with_volume': volume_count,
            'interpretation': self._interpret_liquidity(avg_portfolio_volume)
        }
    
    def _calculate_volatility_health(self, portfolio_data: Dict[str, pd.DataFrame],
                                    holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate volatility-based health (0-100)"""
        # Calculate portfolio returns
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
        
        # Health score based on volatility (lower volatility = higher health)
        # 15% annual vol = 70 score (moderate volatility)
        vol_score = 100 - (portfolio_vol / 0.30) * 100
        vol_score = max(0, min(100, vol_score))
        
        return {
            'score': round(vol_score, 2),
            'portfolio_volatility': round(portfolio_vol * 100, 2),
            'interpretation': self._interpret_volatility(portfolio_vol)
        }
    
    def _calculate_asset_allocation(self, holdings: Dict[str, float]) -> Dict[str, Any]:
        """Calculate asset allocation breakdown"""
        # For simplicity, assume all holdings are equities
        # In production, this would categorize by asset class (stocks, bonds, cash, etc.)
        total_shares = sum(holdings.values())
        
        if total_shares == 0:
            return {'equity': 0, 'cash': 0, 'other': 0}
        
        allocations = {
            'equity': 100,  # All holdings are stocks
            'cash': 0,
            'other': 0
        }
        
        return allocations
    
    def _get_health_category(self, score: float) -> str:
        """Get health category from score"""
        if score >= 80:
            return 'excellent'
        elif score >= 60:
            return 'good'
        elif score >= 40:
            return 'fair'
        elif score >= 20:
            return 'poor'
        else:
            return 'critical'
    
    def _get_health_level_text(self, category: str) -> str:
        """Get human-readable health level"""
        levels = {
            'excellent': 'Excellent Health - Optimal',
            'good': 'Good Health - Healthy',
            'fair': 'Fair Health - Needs Attention',
            'poor': 'Poor Health - Concerning',
            'critical': 'Critical Health - Immediate Action Required'
        }
        return levels.get(category, 'Unknown')
    
    def _interpret_performance(self, annualized_return: float) -> str:
        """Interpret performance level"""
        if annualized_return > 0.20:
            return "Excellent performance - Strong gains"
        elif annualized_return > 0.10:
            return "Good performance - Above market"
        elif annualized_return > 0:
            return "Positive performance - Modest gains"
        elif annualized_return > -0.10:
            return "Negative performance - Below market"
        else:
            return "Poor performance - Significant losses"
    
    def _interpret_diversification(self, hhi: float, num_holdings: int) -> str:
        """Interpret diversification level"""
        if hhi < 0.1 and num_holdings >= 5:
            return "Well-diversified portfolio"
        elif hhi < 0.25 and num_holdings >= 3:
            return "Moderately diversified"
        elif hhi < 0.5:
            return "Somewhat concentrated"
        else:
            return "Highly concentrated - Add more positions"
    
    def _interpret_sharpe(self, sharpe_ratio: float) -> str:
        """Interpret Sharpe ratio"""
        if sharpe_ratio > 2:
            return "Excellent risk-adjusted returns"
        elif sharpe_ratio > 1:
            return "Good risk-adjusted returns"
        elif sharpe_ratio > 0.5:
            return "Moderate risk-adjusted returns"
        elif sharpe_ratio > 0:
            return "Low risk-adjusted returns"
        else:
            return "Poor risk-adjusted returns - High risk, low return"
    
    def _interpret_liquidity(self, avg_volume: float) -> str:
        """Interpret liquidity level"""
        if avg_volume > 10000000:
            return "High liquidity - Easy to trade"
        elif avg_volume > 1000000:
            return "Moderate liquidity - Reasonable trading"
        elif avg_volume > 100000:
            return "Low liquidity - May impact trades"
        else:
            return "Very low liquidity - Trading constraints"
    
    def _interpret_volatility(self, volatility: float) -> str:
        """Interpret volatility level"""
        if volatility < 0.15:
            return "Low volatility - Stable portfolio"
        elif volatility < 0.25:
            return "Moderate volatility - Normal market behavior"
        elif volatility < 0.40:
            return "High volatility - Elevated risk"
        else:
            return "Very high volatility - Significant risk"
    
    def _generate_health_recommendations(self, overall_score: float, health_category: str,
                                         performance_health: Dict, diversification_health: Dict) -> List[str]:
        """Generate health-based recommendations"""
        recommendations = []
        
        if health_category == 'excellent':
            recommendations.append("Excellent portfolio health - Maintain current strategy")
            recommendations.append("Consider rebalancing periodically to maintain diversification")
        elif health_category == 'good':
            recommendations.append("Good portfolio health - Monitor performance regularly")
            recommendations.append("Review concentration levels periodically")
        elif health_category == 'fair':
            recommendations.append("Fair health - Consider rebalancing portfolio")
            recommendations.append("Review underperforming positions")
        elif health_category == 'poor':
            recommendations.append("Poor health - Portfolio requires attention")
            recommendations.append("Consider reducing exposure to high-risk positions")
            recommendations.append("Improve diversification to reduce concentration risk")
        else:  # critical
            recommendations.append("Critical health - Immediate action required")
            recommendations.append("Rebalance portfolio to reduce concentration")
            recommendations.append("Review and potentially replace underperforming positions")
            recommendations.append("Consider defensive assets to reduce volatility")
        
        # Specific recommendations based on components
        if performance_health.get('score', 0) < 40:
            recommendations.append("Underperforming portfolio - Review holdings and strategy")
        
        if diversification_health.get('score', 0) < 50:
            recommendations.append("Poor diversification - Add uncorrelated assets")
        
        return recommendations


# Global portfolio health instance
portfolio_health = PortfolioHealth()