import dash
from dash import dcc, html, Input, Output, State
import dash_bootstrap_components as dbc
import plotly.graph_objects as go
import plotly.express as px
import pandas as pd
import yfinance as yf
from datetime import datetime, timedelta
import numpy as np
import os
from indian_stocks import (
    IndianStockData,
    fetch_indian_stock_data,
    fetch_indian_stock_info,
    get_default_indian_stocks,
    fetch_nse_index_data,
    combine_yfinance_nse_data
)
from crypto_commodities import (
    CryptoData,
    CommodityData,
    MultiAssetData,
    fetch_crypto_data,
    fetch_commodity_data,
    get_default_crypto_symbols,
    get_default_commodity_symbols
)
from portfolio_tracker import PortfolioTracker
from risk_engine import RiskEngine
from portfolio_health import PortfolioHealth

# Initialize Dash app with Bootstrap theme
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.DARKLY], suppress_callback_exceptions=True)

# Initialize portfolio tracker
portfolio_tracker = PortfolioTracker()

# Initialize risk engine
risk_engine = RiskEngine()

# Initialize portfolio health
portfolio_health = PortfolioHealth()

# Default stocks (mixed US and Indian)
DEFAULT_STOCKS = ['AAPL', 'TSLA', 'MSFT', 'GOOGL', 'RELIANCE', 'TCS', 'HDFCBANK', 'INFY']

# Indian stocks for quick selection
INDIAN_STOCKS = ['RELIANCE', 'TCS', 'HDFCBANK', 'INFY', 'ICICIBANK', 'HINDUNILVR', 'ITC', 'SBIN']

# Crypto symbols
CRYPTO_SYMBOLS = ['BTC', 'ETH']

# Commodity symbols
COMMODITY_SYMBOLS = ['GOLD', 'OIL']

# Exchange options
EXCHANGE_OPTIONS = [
    {'label': 'US Stocks (NYSE/NASDAQ)', 'value': 'US'},
    {'label': 'NSE (National Stock Exchange)', 'value': 'NSE'},
    {'label': 'BSE (Bombay Stock Exchange)', 'value': 'BSE'},
    {'label': 'Cryptocurrencies', 'value': 'CRYPTO'},
    {'label': 'Commodities', 'value': 'COMMODITY'}
]


# Technical Indicator Functions
def calculate_sma(data, period):
    """Calculate Simple Moving Average"""
    return data.rolling(window=period).mean()


def calculate_ema(data, period):
    """Calculate Exponential Moving Average"""
    return data.ewm(span=period, adjust=False).mean()


def calculate_rsi(data, period=14):
    """Calculate Relative Strength Index"""
    delta = data.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calculate_macd(data, fast=12, slow=26, signal=9):
    """Calculate MACD (Moving Average Convergence Divergence)"""
    ema_fast = calculate_ema(data, fast)
    ema_slow = calculate_ema(data, slow)
    macd_line = ema_fast - ema_slow
    signal_line = calculate_ema(macd_line, signal)
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def calculate_bollinger_bands(data, period=20, std_dev=2):
    """Calculate Bollinger Bands"""
    sma = calculate_sma(data, period)
    std = data.rolling(window=period).std()
    upper_band = sma + (std * std_dev)
    lower_band = sma - (std * std_dev)
    return upper_band, sma, lower_band


def calculate_atr(high, low, close, period=14):
    """Calculate Average True Range (ATR)"""
    high_low = high - low
    high_close = np.abs(high - close.shift())
    low_close = np.abs(low - close.shift())
    
    true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    atr = true_range.rolling(window=period).mean()
    return atr


def calculate_historical_volatility(data, period=20, annualize=True):
    """Calculate Historical Volatility"""
    log_returns = np.log(data / data.shift(1))
    volatility = log_returns.rolling(window=period).std()
    
    if annualize:
        volatility = volatility * np.sqrt(252)  # Annualize (252 trading days)
    
    return volatility


def calculate_volatility_cone(data, periods=[30, 60, 90, 180]):
    """Calculate Volatility Cone for different time periods"""
    log_returns = np.log(data / data.shift(1)).dropna()
    volatilities = {}
    
    for period in periods:
        if len(log_returns) >= period:
            vol = log_returns.rolling(window=period).std() * np.sqrt(252)
            volatilities[f'{period}d'] = {
                'mean': vol.mean(),
                'std': vol.std(),
                'min': vol.min(),
                'max': vol.max(),
                'percentile_25': vol.quantile(0.25),
                'percentile_75': vol.quantile(0.75)
            }
    
    return volatilities


def calculate_stochastic_oscillator(high, low, close, k_period=14, d_period=3):
    """Calculate Stochastic Oscillator (%K and %D)"""
    # Calculate %K
    low_min = low.rolling(window=k_period).min()
    high_max = high.rolling(window=k_period).max()
    
    # Avoid division by zero
    range_diff = high_max - low_min
    range_diff = range_diff.replace(0, np.nan)
    
    k_percent = 100 * ((close - low_min) / range_diff)
    
    # Calculate %D (smoothed %K)
    d_percent = k_percent.rolling(window=d_period).mean()
    
    return k_percent, d_percent


def calculate_williams_r(high, low, close, period=14):
    """Calculate Williams %R indicator"""
    low_min = low.rolling(window=period).min()
    high_max = high.rolling(window=period).max()
    
    # Avoid division by zero
    range_diff = high_max - low_min
    range_diff = range_diff.replace(0, np.nan)
    
    williams_r = -100 * ((high_max - close) / range_diff)
    
    return williams_r


def calculate_parabolic_sar(high, low, af=0.02, max_af=0.2):
    """Calculate Parabolic SAR (Stop and Reverse) indicator"""
    sar = []
    ep = []
    af_values = []
    trend = 1  # 1 for uptrend, -1 for downtrend
    
    # Initialize
    if len(high) < 2:
        return pd.Series()
    
    # Determine initial trend
    if high.iloc[1] > high.iloc[0]:
        trend = 1
        sar.append(low.iloc[0])
        ep.append(high.iloc[1])
    else:
        trend = -1
        sar.append(high.iloc[0])
        ep.append(low.iloc[1])
    
    af_values.append(af)
    
    for i in range(1, len(high)):
        prev_sar = sar[-1]
        prev_ep = ep[-1]
        prev_af = af_values[-1]
        
        # Calculate SAR
        if trend == 1:
            # Uptrend
            new_sar = prev_sar + prev_af * (prev_ep - prev_sar)
            new_sar = min(new_sar, low.iloc[i-1], low.iloc[i])
            
            # Check for trend reversal
            if low.iloc[i] < new_sar:
                trend = -1
                new_sar = max(high.iloc[i-1], high.iloc[i])
                ep.append(low.iloc[i])
                af_values.append(af)
            else:
                # Update extreme point
                if high.iloc[i] > prev_ep:
                    ep.append(high.iloc[i])
                    # Increase acceleration factor
                    new_af = min(prev_af + af, max_af)
                    af_values.append(new_af)
                else:
                    ep.append(prev_ep)
                    af_values.append(prev_af)
        else:
            # Downtrend
            new_sar = prev_sar + prev_af * (prev_ep - prev_sar)
            new_sar = max(new_sar, high.iloc[i-1], high.iloc[i])
            
            # Check for trend reversal
            if high.iloc[i] > new_sar:
                trend = 1
                new_sar = min(low.iloc[i-1], low.iloc[i])
                ep.append(high.iloc[i])
                af_values.append(af)
            else:
                # Update extreme point
                if low.iloc[i] < prev_ep:
                    ep.append(low.iloc[i])
                    # Increase acceleration factor
                    new_af = min(prev_af + af, max_af)
                    af_values.append(new_af)
                else:
                    ep.append(prev_ep)
                    af_values.append(prev_af)
        
        sar.append(new_sar)
    
    return pd.Series(sar, index=high.index)


def calculate_ichimoku_cloud(high, low, close, tenkan=9, kijun=26, senkou=52):
    """Calculate Ichimoku Cloud components"""
    # Tenkan-sen (Conversion Line)
    tenkan_sen = (high.rolling(window=tenkan).max() + low.rolling(window=tenkan).min()) / 2
    
    # Kijun-sen (Base Line)
    kijun_sen = (high.rolling(window=kijun).max() + low.rolling(window=kijun).min()) / 2
    
    # Senkou Span A (Leading Span A)
    senkou_span_a = ((tenkan_sen + kijun_sen) / 2).shift(kijun)
    
    # Senkou Span B (Leading Span B)
    senkou_span_b = ((high.rolling(window=senkou).max() + low.rolling(window=senkou).min()) / 2).shift(kijun)
    
    # Chikou Span (Lagging Span)
    chikou_span = close.shift(-kijun)
    
    return {
        'tenkan_sen': tenkan_sen,
        'kijun_sen': kijun_sen,
        'senkou_span_a': senkou_span_a,
        'senkou_span_b': senkou_span_b,
        'chikou_span': chikou_span
    }


def calculate_vwap(high, low, close, volume):
    """Calculate Volume Weighted Average Price (VWAP)"""
    typical_price = (high + low + close) / 3
    vwap = (typical_price * volume).cumsum() / volume.cumsum()
    return vwap


def calculate_mfi(high, low, close, volume, period=14):
    """Calculate Money Flow Index (MFI)"""
    typical_price = (high + low + close) / 3
    money_flow = typical_price * volume
    
    # Calculate positive and negative money flow
    positive_mf = money_flow.where(typical_price > typical_price.shift(), 0)
    negative_mf = money_flow.where(typical_price < typical_price.shift(), 0)
    
    # Calculate money ratio
    positive_mf_sum = positive_mf.rolling(window=period).sum()
    negative_mf_sum = negative_mf.rolling(window=period).sum()
    
    # Avoid division by zero
    money_ratio = positive_mf_sum / negative_mf_sum.replace(0, np.nan)
    
    # Calculate MFI
    mfi = 100 - (100 / (1 + money_ratio))
    
    return mfi


def calculate_adx(high, low, close, period=14):
    """Calculate Average Directional Index (ADX)"""
    # Calculate True Range
    high_low = high - low
    high_close = np.abs(high - close.shift())
    low_close = np.abs(low - close.shift())
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    
    # Calculate +DM and -DM
    plus_dm = high.diff()
    minus_dm = -low.diff()
    
    plus_dm = plus_dm.where((plus_dm > 0) & (plus_dm > minus_dm), 0)
    minus_dm = minus_dm.where((minus_dm > 0) & (minus_dm > plus_dm), 0)
    
    # Calculate smoothed TR, +DM, -DM
    atr = tr.rolling(window=period).mean()
    plus_di = 100 * (plus_dm.rolling(window=period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(window=period).mean() / atr)
    
    # Calculate DX
    dx = 100 * np.abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)
    
    # Calculate ADX
    adx = dx.rolling(window=period).mean()
    
    return adx, plus_di, minus_di


def calculate_cci(high, low, close, period=20):
    """Calculate Commodity Channel Index (CCI)"""
    typical_price = (high + low + close) / 3
    sma = typical_price.rolling(window=period).mean()
    mean_deviation = typical_price.rolling(window=period).apply(lambda x: np.abs(x - x.mean()).mean())
    
    # Avoid division by zero
    mean_deviation = mean_deviation.replace(0, np.nan)
    
    cci = (typical_price - sma) / (0.015 * mean_deviation)
    
    return cci

app.layout = dbc.Container([
    dbc.Row([
        dbc.Col([
            html.H1("Stock Market Dashboard", className="text-center mb-4"),
            html.Hr()
        ])
    ]),

    # Filters Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Filters", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Exchange"),
                            dcc.Dropdown(
                                id='exchange',
                                options=EXCHANGE_OPTIONS,
                                value='US',
                                className='mb-2'
                            )
                        ], md=4),
                        dbc.Col([
                            html.Label("Stock Symbols (comma-separated)"),
                            dcc.Input(
                                id='stock-symbols',
                                type='text',
                                value=','.join(DEFAULT_STOCKS),
                                className='form-control mb-2'
                            )
                        ], md=4),
                        dbc.Col([
                            html.Label("Quick Select"),
                            dcc.Dropdown(
                                id='quick-select',
                                options=[
                                    {'label': 'US Tech Stocks', 'value': 'US_TECH'},
                                    {'label': 'Indian Nifty 50', 'value': 'NIFTY50'},
                                    {'label': 'Indian Top 8', 'value': 'INDIAN_TOP8'},
                                    {'label': 'Cryptocurrencies (BTC, ETH)', 'value': 'CRYPTO'},
                                    {'label': 'Commodities (Gold, Oil)', 'value': 'COMMODITY'}
                                ],
                                value=None,
                                placeholder='Select preset...',
                                className='mb-2'
                            )
                        ], md=4)
                    ]),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Date Range"),
                            dcc.DatePickerRange(
                                id='date-range',
                                start_date=(datetime.now() - timedelta(days=90)).date(),
                                end_date=datetime.now().date(),
                                className='mb-2'
                            )
                        ], md=4),
                        dbc.Col([
                            html.Label("Interval"),
                            dcc.Dropdown(
                                id='interval',
                                options=[
                                    {'label': 'Daily', 'value': '1d'},
                                    {'label': 'Weekly', 'value': '1wk'},
                                    {'label': 'Monthly', 'value': '1mo'}
                                ],
                                value='1d',
                                className='mb-2'
                            )
                        ], md=4),
                        dbc.Col([
                            html.Label(""),
                            dbc.Button("Apply Filters", id='apply-filters', color='primary', className='mt-2')
                        ], md=4)
                    ])
                ])
            ])
        ], className='mb-4')
    ]),

    # Performance Metrics
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Performance Metrics", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.H4(id='metric-portfolio-value', className="text-success"),
                            html.P("Portfolio Value", className="card-text text-muted")
                        ], md=3),
                        dbc.Col([
                            html.H4(id='metric-total-gain', className="text-info"),
                            html.P("Total Gain/Loss", className="card-text text-muted")
                        ], md=3),
                        dbc.Col([
                            html.H4(id='metric-top-gainer', className="text-success"),
                            html.P("Top Gainer", className="card-text text-muted")
                        ], md=3),
                        dbc.Col([
                            html.H4(id='metric-top-loser', className="text-danger"),
                            html.P("Top Loser", className="card-text text-muted")
                        ], md=3)
                    ])
                ])
            ])
        ], className='mb-4')
    ]),

    # Portfolio Tracking Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Portfolio Management", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Symbol"),
                            dcc.Input(id='tx-symbol', type='text', placeholder='AAPL', className='form-control mb-2')
                        ], md=2),
                        dbc.Col([
                            html.Label("Action"),
                            dcc.Dropdown(
                                id='tx-action',
                                options=[{'label': 'Buy', 'value': 'buy'}, {'label': 'Sell', 'value': 'sell'}],
                                value='buy',
                                className='mb-2'
                            )
                        ], md=2),
                        dbc.Col([
                            html.Label("Quantity"),
                            dcc.Input(id='tx-quantity', type='number', placeholder='10', className='form-control mb-2')
                        ], md=2),
                        dbc.Col([
                            html.Label("Price"),
                            dcc.Input(id='tx-price', type='number', placeholder='150.00', className='form-control mb-2')
                        ], md=2),
                        dbc.Col([
                            html.Label("Asset Type"),
                            dcc.Dropdown(
                                id='tx-asset-type',
                                options=[
                                    {'label': 'Stock', 'value': 'stock'},
                                    {'label': 'Crypto', 'value': 'crypto'},
                                    {'label': 'Commodity', 'value': 'commodity'}
                                ],
                                value='stock',
                                className='mb-2'
                            )
                        ], md=2),
                        dbc.Col([
                            html.Label(""),
                            dbc.Button("Add Transaction", id='add-tx-btn', color='success', className='mt-2')
                        ], md=2)
                    ])
                ])
            ])
        ], className='mb-4')
    ]),

    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Current Holdings", className="card-title"),
                    html.Div(id='portfolio-holdings')
                ])
            ])
        ], md=6),
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Transaction History", className="card-title"),
                    html.Div(id='transaction-history')
                ])
            ])
        ], md=6)
    ], className='mb-4'),

    # Advanced Portfolio Metrics Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Advanced Portfolio Metrics", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.H4(id='metric-cagr', className="text-info"),
                            html.P("CAGR (%)", className="card-text text-muted")
                        ], md=3),
                        dbc.Col([
                            html.H4(id='metric-sharpe', className="text-warning"),
                            html.P("Sharpe Ratio", className="card-text text-muted")
                        ], md=3),
                        dbc.Col([
                            html.H4(id='metric-sortino', className="text-success"),
                            html.P("Sortino Ratio", className="card-text text-muted")
                        ], md=3),
                        dbc.Col([
                            html.H4(id='metric-drawdown', className="text-danger"),
                            html.P("Max Drawdown (%)", className="card-text text-muted")
                        ], md=3)
                    ])
                ])
            ])
        ], className='mb-4')
    ]),

    # Charts Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Price Comparison Chart", className="card-title"),
                    dcc.Graph(id='price-comparison-chart')
                ])
            ])
        ], md=12)
    ], className='mb-4'),

    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Performance Comparison", className="card-title"),
                    dcc.Graph(id='performance-bar-chart')
                ])
            ])
        ], md=6),
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Volume Comparison", className="card-title"),
                    dcc.Graph(id='volume-bar-chart')
                ])
            ])
        ], md=6)
    ], className='mb-4'),

    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Risk Metrics", className="card-title"),
                    dcc.Graph(id='risk-metrics-chart')
                ])
            ])
        ], md=6),
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Correlation Matrix", className="card-title"),
                    dcc.Graph(id='correlation-chart')
                ])
            ])
        ], md=6)
    ], className='mb-4'),

    # Advanced Risk Score Engine Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Advanced Risk Score Engine", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Select Stock for Risk Analysis"),
                            dcc.Dropdown(
                                id='risk-stock',
                                options=[],
                                value=None,
                                className='mb-2'
                            )
                        ], md=6),
                        dbc.Col([
                            html.Label("Analysis Type"),
                            dcc.Dropdown(
                                id='risk-analysis-type',
                                options=[
                                    {'label': 'Single Stock Analysis', 'value': 'stock'},
                                    {'label': 'Portfolio Analysis', 'value': 'portfolio'}
                                ],
                                value='stock',
                                className='mb-2'
                            )
                        ], md=6)
                    ]),
                    html.Div(id='risk-score-display')
                ])
            ])
        ], md=12)
    ], className='mb-4'),

    # Portfolio Health Dashboard Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Portfolio Health Dashboard", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Analysis Type"),
                            dcc.Dropdown(
                                id='health-analysis-type',
                                options=[
                                    {'label': 'Full Portfolio Health', 'value': 'full'},
                                    {'label': 'Performance Health', 'value': 'performance'},
                                    {'label': 'Diversification Health', 'value': 'diversification'}
                                ],
                                value='full',
                                className='mb-2'
                            )
                        ], md=6),
                        dbc.Col([
                            html.Label("Time Period"),
                            dcc.Dropdown(
                                id='health-time-period',
                                options=[
                                    {'label': '30 Days', 'value': 30},
                                    {'label': '60 Days', 'value': 60},
                                    {'label': '90 Days', 'value': 90},
                                    {'label': '1 Year', 'value': 365}
                                ],
                                value=90,
                                className='mb-2'
                            )
                        ], md=6)
                    ]),
                    html.Div(id='health-dashboard-display')
                ])
            ])
        ], md=12)
    ], className='mb-4'),

    # Technical Indicators Section
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Technical Indicators", className="card-title"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Select Stock for Indicators"),
                            dcc.Dropdown(
                                id='indicator-stock',
                                options=[],
                                value=None,
                                className='mb-2'
                            )
                        ], md=6),
                        dbc.Col([
                            html.Label("Indicator Type"),
                            dcc.Dropdown(
                                id='indicator-type',
                                options=[
                                    {'label': 'Moving Averages (SMA/EMA)', 'value': 'ma'},
                                    {'label': 'RSI', 'value': 'rsi'},
                                    {'label': 'MACD', 'value': 'macd'},
                                    {'label': 'Bollinger Bands', 'value': 'bollinger'},
                                    {'label': 'ATR (Average True Range)', 'value': 'atr'},
                                    {'label': 'Historical Volatility', 'value': 'volatility'},
                                    {'label': 'Volatility Cone', 'value': 'volatility_cone'},
                                    {'label': 'Stochastic Oscillator', 'value': 'stochastic'},
                                    {'label': 'Williams %R', 'value': 'williams_r'},
                                    {'label': 'Parabolic SAR', 'value': 'parabolic_sar'},
                                    {'label': 'Ichimoku Cloud', 'value': 'ichimoku'},
                                    {'label': 'VWAP', 'value': 'vwap'},
                                    {'label': 'Money Flow Index (MFI)', 'value': 'mfi'},
                                    {'label': 'ADX (Average Directional Index)', 'value': 'adx'},
                                    {'label': 'CCI (Commodity Channel Index)', 'value': 'cci'}
                                ],
                                value='ma',
                                className='mb-2'
                            )
                        ], md=6)
                    ])
                ])
            ])
        ], className='mb-4')
    ]),

    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Technical Analysis Chart", className="card-title"),
                    dcc.Graph(id='technical-indicators-chart')
                ])
            ])
        ], md=12)
    ], className='mb-4'),

    # Stock Details Table
    dbc.Row([
        dbc.Col([
            dbc.Card([
                dbc.CardBody([
                    html.H5("Stock Details", className="card-title"),
                    html.Div(id='stock-details-table')
                ])
            ])
        ])
    ]),

    dcc.Interval(
        id='interval-component',
        interval=15*1000,  # Update every 15 seconds
        n_intervals=0
    )
], fluid=True)


@app.callback(
    Output('stock-symbols', 'value'),
    [Input('quick-select', 'value'),
     Input('exchange', 'value')]
)
def update_stock_symbols(quick_select, exchange):
    """Update stock symbols based on quick select and exchange."""
    if quick_select == 'US_TECH':
        return ','.join(['AAPL', 'TSLA', 'MSFT', 'GOOGL', 'AMZN', 'NVDA', 'META', 'NFLX'])
    elif quick_select == 'NIFTY50':
        fetcher = IndianStockData('NSE')
        return ','.join(fetcher.get_nifty50_symbols())
    elif quick_select == 'INDIAN_TOP8':
        return ','.join(INDIAN_STOCKS)
    elif quick_select == 'CRYPTO':
        return ','.join(CRYPTO_SYMBOLS)
    elif quick_select == 'COMMODITY':
        return ','.join(COMMODITY_SYMBOLS)
    elif exchange == 'NSE':
        return ','.join(get_default_indian_stocks('NSE'))
    elif exchange == 'BSE':
        return ','.join(get_default_indian_stocks('BSE'))
    elif exchange == 'CRYPTO':
        return ','.join(CRYPTO_SYMBOLS)
    elif exchange == 'COMMODITY':
        return ','.join(COMMODITY_SYMBOLS)
    else:
        return ','.join(DEFAULT_STOCKS)


@app.callback(
    [Output('metric-portfolio-value', 'children'),
     Output('metric-total-gain', 'children'),
     Output('metric-top-gainer', 'children'),
     Output('metric-top-loser', 'children'),
     Output('price-comparison-chart', 'figure'),
     Output('performance-bar-chart', 'figure'),
     Output('volume-bar-chart', 'figure'),
     Output('risk-metrics-chart', 'figure'),
     Output('correlation-chart', 'figure'),
     Output('stock-details-table', 'children'),
     Output('indicator-stock', 'options'),
     Output('risk-stock', 'options')],
    [Input('apply-filters', 'n_clicks'),
     Input('interval-component', 'n_intervals')],
    [State('stock-symbols', 'value'),
     State('date-range', 'start_date'),
     State('date-range', 'end_date'),
     State('interval', 'value'),
     State('exchange', 'value')]
)
def update_dashboard(n_clicks, n_intervals, symbols, start_date, end_date, interval, exchange):
    # Parse symbols
    symbol_list = [s.strip().upper() for s in symbols.split(',') if s.strip()]
    
    if not symbol_list:
        return "N/A", "N/A", "N/A", "N/A", go.Figure(), go.Figure(), go.Figure(), go.Figure(), go.Figure(), html.P("No stocks selected")
    
    # Fetch historical data for all stocks
    stock_data = {}
    
    for symbol in symbol_list:
        try:
            if exchange in ['NSE', 'BSE']:
                # Use Indian stock data fetcher
                data = fetch_indian_stock_data(symbol, start_date, end_date, exchange, interval)
                if not data.empty:
                    stock_data[symbol] = data
            elif exchange == 'CRYPTO':
                # Use crypto data fetcher
                data = fetch_crypto_data(symbol, start_date, end_date, interval)
                if not data.empty:
                    stock_data[symbol] = data
            elif exchange == 'COMMODITY':
                # Use commodity data fetcher
                data = fetch_commodity_data(symbol, start_date, end_date, interval)
                if not data.empty:
                    stock_data[symbol] = data
            else:
                # Use yfinance for US stocks
                ticker = yf.Ticker(symbol)
                hist = ticker.history(start=start_date, end=end_date, interval=interval)
                if not hist.empty:
                    stock_data[symbol] = hist
        except Exception as e:
            print(f"Error fetching data for {symbol}: {e}")
    
    if not stock_data:
        return "N/A", "N/A", "N/A", "N/A", go.Figure(), go.Figure(), go.Figure(), go.Figure(), go.Figure(), html.P("No data available")
    
    # Calculate metrics
    portfolio_value = 0
    total_gain = 0
    stock_metrics = []
    
    for symbol, data in stock_data.items():
        if not data.empty:
            start_price = data['Close'].iloc[0]
            end_price = data['Close'].iloc[-1]
            gain = end_price - start_price
            gain_pct = (gain / start_price) * 100
            volume = data['Volume'].mean()
            
            # Calculate risk metrics
            returns = data['Close'].pct_change().dropna()
            volatility = returns.std() * np.sqrt(252)  # Annualized volatility
            sharpe_ratio = (returns.mean() * 252) / (returns.std() * np.sqrt(252)) if returns.std() > 0 else 0
            
            portfolio_value += end_price
            total_gain += gain
            
            stock_metrics.append({
                'symbol': symbol,
                'start_price': start_price,
                'end_price': end_price,
                'gain': gain,
                'gain_pct': gain_pct,
                'volume': volume,
                'volatility': volatility,
                'sharpe_ratio': sharpe_ratio,
                'returns': returns
            })
    
    # Find top gainer and loser
    if stock_metrics:
        top_gainer = max(stock_metrics, key=lambda x: x['gain_pct'])
        top_loser = min(stock_metrics, key=lambda x: x['gain_pct'])
    else:
        top_gainer = {'symbol': 'N/A', 'gain_pct': 0}
        top_loser = {'symbol': 'N/A', 'gain_pct': 0}
    
    # Create price comparison chart
    price_fig = go.Figure()
    for symbol, data in stock_data.items():
        price_fig.add_trace(go.Scatter(
            x=data.index,
            y=data['Close'],
            name=symbol,
            mode='lines'
        ))
    price_fig.update_layout(
        title="Stock Price Comparison",
        xaxis_title="Date",
        yaxis_title="Price ($)",
        template='plotly_dark',
        hovermode='x unified'
    )
    
    # Create performance bar chart
    perf_fig = go.Figure(data=[
        go.Bar(
            x=[m['symbol'] for m in stock_metrics],
            y=[m['gain_pct'] for m in stock_metrics],
            marker_color=['green' if m['gain_pct'] >= 0 else 'red' for m in stock_metrics]
        )
    ])
    perf_fig.update_layout(
        title="Performance (%)",
        xaxis_title="Stock",
        yaxis_title="Gain/Loss %",
        template='plotly_dark'
    )
    
    # Create volume bar chart
    vol_fig = go.Figure(data=[
        go.Bar(
            x=[m['symbol'] for m in stock_metrics],
            y=[m['volume'] for m in stock_metrics]
        )
    ])
    vol_fig.update_layout(
        title="Average Volume",
        xaxis_title="Stock",
        yaxis_title="Volume",
        template='plotly_dark'
    )
    
    # Create risk metrics chart
    risk_fig = go.Figure(data=[
        go.Bar(
            name='Volatility',
            x=[m['symbol'] for m in stock_metrics],
            y=[m['volatility'] for m in stock_metrics]
        ),
        go.Bar(
            name='Sharpe Ratio',
            x=[m['symbol'] for m in stock_metrics],
            y=[m['sharpe_ratio'] for m in stock_metrics]
        )
    ])
    risk_fig.update_layout(
        title="Risk Metrics",
        xaxis_title="Stock",
        yaxis_title="Value",
        template='plotly_dark',
        barmode='group'
    )
    
    # Create correlation matrix
    if len(stock_metrics) > 1:
        returns_df = pd.DataFrame({m['symbol']: m['returns'] for m in stock_metrics})
        correlation_matrix = returns_df.corr()
        
        corr_fig = go.Figure(data=go.Heatmap(
            z=correlation_matrix.values,
            x=correlation_matrix.columns,
            y=correlation_matrix.columns,
            colorscale='RdBu',
            zmid=0
        ))
        corr_fig.update_layout(
            title="Correlation Matrix",
            template='plotly_dark'
        )
    else:
        corr_fig = go.Figure()
        corr_fig.update_layout(
            title="Correlation Matrix (Need at least 2 stocks)",
            template='plotly_dark'
        )
    
    # Create details table
    table_rows = []
    for m in stock_metrics:
        table_rows.append(
            html.Tr([
                html.Td(m['symbol']),
                html.Td(f"${m['end_price']:.2f}"),
                html.Td(f"${m['gain']:.2f}"),
                html.Td(f"{m['gain_pct']:.2f}%", style={'color': 'green' if m['gain_pct'] >= 0 else 'red'}),
                html.Td(f"{m['volume']:,.0f}"),
                html.Td(f"{m['volatility']:.2f}"),
                html.Td(f"{m['sharpe_ratio']:.2f}")
            ])
        )
    
    table = dbc.Table([
        html.Thead([
            html.Tr([
                html.Th("Symbol"),
                html.Th("Current Price"),
                html.Th("Gain/Loss"),
                html.Th("Change %"),
                html.Th("Avg Volume"),
                html.Th("Volatility"),
                html.Th("Sharpe Ratio")
            ])
        ]),
        html.Tbody(table_rows)
    ], striped=True, bordered=True, hover=True, dark=True)
    
    # Create dropdown options for indicator stock selection
    indicator_options = [{'label': symbol, 'value': symbol} for symbol in symbol_list]
    
    # Create dropdown options for risk analysis
    risk_options = [{'label': symbol, 'value': symbol} for symbol in symbol_list]
    
    # Initial health dashboard placeholder
    health_placeholder = html.Div("Select stocks and apply filters to see portfolio health analysis")
    
    return (
        f"${portfolio_value:.2f}",
        f"${total_gain:.2f}",
        f"{top_gainer['symbol']} ({top_gainer['gain_pct']:.2f}%)",
        f"{top_loser['symbol']} ({top_loser['gain_pct']:.2f}%)",
        price_fig,
        perf_fig,
        vol_fig,
        risk_fig,
        corr_fig,
        table,
        indicator_options,
        risk_options,
        health_placeholder
    )


@app.callback(
    Output('technical-indicators-chart', 'figure'),
    [Input('indicator-stock', 'value'),
     Input('indicator-type', 'value')],
    [State('stock-symbols', 'value'),
     State('date-range', 'start_date'),
     State('date-range', 'end_date'),
     State('interval', 'value')]
)
def update_technical_indicators(selected_stock, indicator_type, symbols, start_date, end_date, interval):
    if not selected_stock:
        return go.Figure()
    
    try:
        ticker = yf.Ticker(selected_stock)
        data = ticker.history(start=start_date, end=end_date, interval=interval)
        
        if data.empty:
            return go.Figure()
        
        fig = go.Figure()
        
        if indicator_type == 'ma':
            # Moving Averages
            fig.add_trace(go.Scatter(
                x=data.index,
                y=data['Close'],
                name='Price',
                mode='lines',
                line=dict(color='white')
            ))
            
            sma_20 = calculate_sma(data['Close'], 20)
            sma_50 = calculate_sma(data['Close'], 50)
            ema_20 = calculate_ema(data['Close'], 20)
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=sma_20,
                name='SMA 20',
                mode='lines',
                line=dict(color='blue')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=sma_50,
                name='SMA 50',
                mode='lines',
                line=dict(color='orange')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=ema_20,
                name='EMA 20',
                mode='lines',
                line=dict(color='green')
            ))
            
            fig.update_layout(
                title=f"{selected_stock} - Moving Averages",
                xaxis_title="Date",
                yaxis_title="Price",
                template='plotly_dark'
            )
            
        elif indicator_type == 'rsi':
            # RSI
            rsi = calculate_rsi(data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=rsi,
                name='RSI',
                mode='lines',
                line=dict(color='cyan')
            ))
            
            fig.add_hline(y=70, line_dash="dash", line_color="red", annotation_text="Overbought")
            fig.add_hline(y=30, line_dash="dash", line_color="green", annotation_text="Oversold")
            
            fig.update_layout(
                title=f"{selected_stock} - RSI (14)",
                xaxis_title="Date",
                yaxis_title="RSI",
                template='plotly_dark',
                yaxis=dict(range=[0, 100])
            )
            
        elif indicator_type == 'macd':
            # MACD
            macd_line, signal_line, histogram = calculate_macd(data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=macd_line,
                name='MACD Line',
                mode='lines',
                line=dict(color='blue')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=signal_line,
                name='Signal Line',
                mode='lines',
                line=dict(color='orange')
            ))
            
            fig.add_trace(go.Bar(
                x=data.index,
                y=histogram,
                name='Histogram',
                marker_color=['green' if h > 0 else 'red' for h in histogram]
            ))
            
            fig.update_layout(
                title=f"{selected_stock} - MACD",
                xaxis_title="Date",
                yaxis_title="Value",
                template='plotly_dark'
            )
            
        elif indicator_type == 'bollinger':
            # Bollinger Bands
            upper_band, sma, lower_band = calculate_bollinger_bands(data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=data['Close'],
                name='Price',
                mode='lines',
                line=dict(color='white')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=upper_band,
                name='Upper Band',
                mode='lines',
                line=dict(color='red', dash='dash')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=sma,
                name='SMA 20',
                mode='lines',
                line=dict(color='blue')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=lower_band,
                name='Lower Band',
                mode='lines',
                line=dict(color='green', dash='dash'),
                fill='tonexty',
                fillcolor='rgba(0, 255, 0, 0.1)'
            ))
            
            fig.update_layout(
                title=f"{selected_stock} - Bollinger Bands",
                xaxis_title="Date",
                yaxis_title="Price",
                template='plotly_dark'
            )
        
        elif indicator_type == 'atr':
            # ATR (Average True Range)
            atr = calculate_atr(data['High'], data['Low'], data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=data['Close'],
                name='Price',
                mode='lines',
                line=dict(color='white'),
                yaxis='y1'
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=atr,
                name='ATR (14)',
                mode='lines',
                line=dict(color='orange'),
                yaxis='y2'
            ))
            
            fig.update_layout(
                title=f"{selected_stock} - Average True Range (ATR)",
                xaxis_title="Date",
                yaxis_title="Price",
                yaxis2=dict(
                    title="ATR",
                    overlaying='y',
                    side='right',
                    showgrid=False
                ),
                template='plotly_dark'
            )
            
        elif indicator_type == 'volatility':
            # Historical Volatility
            hist_vol = calculate_historical_volatility(data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=hist_vol,
                name='Historical Volatility (20d)',
                mode='lines',
                line=dict(color='purple')
            ))
            
            fig.add_hline(y=hist_vol.mean(), line_dash="dash", line_color="white", 
                         annotation_text=f"Avg: {hist_vol.mean():.2f}%")
            
            fig.update_layout(
                title=f"{selected_stock} - Historical Volatility (20-day, Annualized)",
                xaxis_title="Date",
                yaxis_title="Volatility (%)",
                template='plotly_dark'
            )
            
        elif indicator_type == 'volatility_cone':
            # Volatility Cone
            vol_cone = calculate_volatility_cone(data['Close'])
            
            if vol_cone:
                periods = list(vol_cone.keys())
                means = [vol_cone[p]['mean'] * 100 for p in periods]
                mins = [vol_cone[p]['min'] * 100 for p in periods]
                maxs = [vol_cone[p]['max'] * 100 for p in periods]
                p25 = [vol_cone[p]['percentile_25'] * 100 for p in periods]
                p75 = [vol_cone[p]['percentile_75'] * 100 for p in periods]
                
                fig.add_trace(go.Scatter(
                    x=periods,
                    y=means,
                    name='Mean',
                    mode='lines+markers',
                    line=dict(color='white')
                ))
                
                fig.add_trace(go.Scatter(
                    x=periods,
                    y=maxs,
                    name='Max',
                    mode='lines+markers',
                    line=dict(color='red')
                ))
                
                fig.add_trace(go.Scatter(
                    x=periods,
                    y=mins,
                    name='Min',
                    mode='lines+markers',
                    line=dict(color='green')
                ))
                
                fig.add_trace(go.Scatter(
                    x=periods,
                    y=p75,
                    name='75th Percentile',
                    mode='lines+markers',
                    line=dict(color='orange', dash='dash')
                ))
                
                fig.add_trace(go.Scatter(
                    x=periods,
                    y=p25,
                    name='25th Percentile',
                    mode='lines+markers',
                    line=dict(color='cyan', dash='dash')
                ))
                
                fig.update_layout(
                    title=f"{selected_stock} - Volatility Cone",
                    xaxis_title="Period",
                    yaxis_title="Volatility (%)",
                    template='plotly_dark'
                )
            else:
                fig.update_layout(
                    title="Insufficient data for Volatility Cone",
                    template='plotly_dark'
                )
            
        elif indicator_type == 'stochastic':
            # Stochastic Oscillator
            k_percent, d_percent = calculate_stochastic_oscillator(
                data['High'], data['Low'], data['Close']
            )
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=k_percent,
                name='%K (14)',
                mode='lines',
                line=dict(color='cyan')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=d_percent,
                name='%D (3)',
                mode='lines',
                line=dict(color='orange')
            ))
            
            fig.add_hline(y=80, line_dash="dash", line_color="red", annotation_text="Overbought")
            fig.add_hline(y=20, line_dash="dash", line_color="green", annotation_text="Oversold")
            
            fig.update_layout(
                title=f"{selected_stock} - Stochastic Oscillator (%K, %D)",
                xaxis_title="Date",
                yaxis_title="Value",
                template='plotly_dark',
                yaxis=dict(range=[0, 100])
            )
            
        elif indicator_type == 'williams_r':
            # Williams %R
            williams_r = calculate_williams_r(data['High'], data['Low'], data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=williams_r,
                name='Williams %R (14)',
                mode='lines',
                line=dict(color='magenta')
            ))
            
            fig.add_hline(y=-20, line_dash="dash", line_color="red", annotation_text="Overbought")
            fig.add_hline(y=-80, line_dash="dash", line_color="green", annotation_text="Oversold")
            
            fig.update_layout(
                title=f"{selected_stock} - Williams %R (14)",
                xaxis_title="Date",
                yaxis_title="Williams %R",
                template='plotly_dark',
                yaxis=dict(range=[-100, 0])
            )
            
        elif indicator_type == 'parabolic_sar':
            # Parabolic SAR
            psar = calculate_parabolic_sar(data['High'], data['Low'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=data['Close'],
                name='Price',
                mode='lines',
                line=dict(color='white')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=psar,
                name='Parabolic SAR',
                mode='markers',
                marker=dict(
                    size=8,
                    color=['green' if data['Close'].iloc[i] > psar.iloc[i] else 'red' 
                           for i in range(len(data))]
                )
            ))
            
            fig.update_layout(
                title=f"{selected_stock} - Parabolic SAR",
                xaxis_title="Date",
                yaxis_title="Price",
                template='plotly_dark'
            )
            
        elif indicator_type == 'ichimoku':
            # Ichimoku Cloud
            ichimoku = calculate_ichimoku_cloud(data['High'], data['Low'], data['Close'])
            
            # Price line
            fig.add_trace(go.Scatter(
                x=data.index,
                y=data['Close'],
                name='Price',
                mode='lines',
                line=dict(color='white')
            ))
            
            # Tenkan-sen (Conversion Line)
            fig.add_trace(go.Scatter(
                x=data.index,
                y=ichimoku['tenkan_sen'],
                name='Tenkan-sen (9)',
                mode='lines',
                line=dict(color='blue')
            ))
            
            # Kijun-sen (Base Line)
            fig.add_trace(go.Scatter(
                x=data.index,
                y=ichimoku['kijun_sen'],
                name='Kijun-sen (26)',
                mode='lines',
                line=dict(color='red')
            ))
            
            # Senkou Span A (Leading Span A)
            fig.add_trace(go.Scatter(
                x=data.index,
                y=ichimoku['senkou_span_a'],
                name='Senkou Span A',
                mode='lines',
                line=dict(color='green', dash='dash'),
                fill=None
            ))
            
            # Senkou Span B (Leading Span B)
            fig.add_trace(go.Scatter(
                x=data.index,
                y=ichimoku['senkou_span_b'],
                name='Senkou Span B',
                mode='lines',
                line=dict(color='orange', dash='dash'),
                fill='tonexty',
                fillcolor='rgba(0, 255, 0, 0.1)'
            ))
            
            # Chikou Span (Lagging Span)
            fig.add_trace(go.Scatter(
                x=data.index,
                y=ichimoku['chikou_span'],
                name='Chikou Span (26)',
                mode='lines',
                line=dict(color='purple')
            ))
            
            fig.update_layout(
                title=f"{selected_stock} - Ichimoku Cloud",
                xaxis_title="Date",
                yaxis_title="Price",
                template='plotly_dark'
            )
            
        elif indicator_type == 'vwap':
            # VWAP (Volume Weighted Average Price)
            if 'Volume' in data.columns:
                vwap = calculate_vwap(data['High'], data['Low'], data['Close'], data['Volume'])
                
                fig.add_trace(go.Scatter(
                    x=data.index,
                    y=data['Close'],
                    name='Price',
                    mode='lines',
                    line=dict(color='white')
                ))
                
                fig.add_trace(go.Scatter(
                    x=data.index,
                    y=vwap,
                    name='VWAP',
                    mode='lines',
                    line=dict(color='orange', dash='dash')
                ))
                
                fig.update_layout(
                    title=f"{selected_stock} - Volume Weighted Average Price (VWAP)",
                    xaxis_title="Date",
                    yaxis_title="Price",
                    template='plotly_dark'
                )
            else:
                fig.update_layout(
                    title="Volume data not available for VWAP",
                    template='plotly_dark'
                )
            
        elif indicator_type == 'mfi':
            # Money Flow Index (MFI)
            if 'Volume' in data.columns:
                mfi = calculate_mfi(data['High'], data['Low'], data['Close'], data['Volume'])
                
                fig.add_trace(go.Scatter(
                    x=data.index,
                    y=mfi,
                    name='MFI (14)',
                    mode='lines',
                    line=dict(color='yellow')
                ))
                
                fig.add_hline(y=80, line_dash="dash", line_color="red", annotation_text="Overbought")
                fig.add_hline(y=20, line_dash="dash", line_color="green", annotation_text="Oversold")
                
                fig.update_layout(
                    title=f"{selected_stock} - Money Flow Index (MFI, 14)",
                    xaxis_title="Date",
                    yaxis_title="MFI",
                    template='plotly_dark',
                    yaxis=dict(range=[0, 100])
                )
            else:
                fig.update_layout(
                    title="Volume data not available for MFI",
                    template='plotly_dark'
                )
            
        elif indicator_type == 'adx':
            # ADX (Average Directional Index)
            adx, plus_di, minus_di = calculate_adx(data['High'], data['Low'], data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=adx,
                name='ADX (14)',
                mode='lines',
                line=dict(color='white')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=plus_di,
                name='+DI (14)',
                mode='lines',
                line=dict(color='green')
            ))
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=minus_di,
                name='-DI (14)',
                mode='lines',
                line=dict(color='red')
            ))
            
            fig.add_hline(y=25, line_dash="dash", line_color="yellow", annotation_text="Weak Trend")
            fig.add_hline(y=50, line_dash="dash", line_color="orange", annotation_text="Strong Trend")
            
            fig.update_layout(
                title=f"{selected_stock} - Average Directional Index (ADX, 14)",
                xaxis_title="Date",
                yaxis_title="Value",
                template='plotly_dark'
            )
            
        elif indicator_type == 'cci':
            # CCI (Commodity Channel Index)
            cci = calculate_cci(data['High'], data['Low'], data['Close'])
            
            fig.add_trace(go.Scatter(
                x=data.index,
                y=cci,
                name='CCI (20)',
                mode='lines',
                line=dict(color='cyan')
            ))
            
            fig.add_hline(y=100, line_dash="dash", line_color="red", annotation_text="Overbought")
            fig.add_hline(y=-100, line_dash="dash", line_color="green", annotation_text="Oversold")
            fig.add_hline(y=0, line_dash="dash", line_color="white", annotation_text="Zero")
            
            fig.update_layout(
                title=f"{selected_stock} - Commodity Channel Index (CCI, 20)",
                xaxis_title="Date",
                yaxis_title="CCI",
                template='plotly_dark'
            )
        
        return fig
        
    except Exception as e:
        print(f"Error generating technical indicators: {e}")
        return fig


# Risk Score Engine Callbacks

@app.callback(
    Output('risk-stock', 'options'),
    [Input('stock-symbols', 'value')]
)
def update_risk_stock_options(symbols):
    """Update risk analysis stock dropdown options"""
    if symbols:
        symbol_list = [s.strip() for s in symbols.split(',')]
        return [{'label': symbol, 'value': symbol} for symbol in symbol_list]
    return []


@app.callback(
    Output('risk-score-display', 'children'),
    [Input('risk-stock', 'value'),
     Input('risk-analysis-type', 'value')],
    [State('stock-symbols', 'value'),
     State('date-range', 'start_date'),
     State('date-range', 'end_date')]
)
def update_risk_score_display(selected_stock, analysis_type, symbols, start_date, end_date):
    """Update risk score display"""
    if not symbols:
        return html.Div("Please select stocks to analyze")
    
    symbol_list = [s.strip() for s in symbols.split(',')]
    
    try:
        if analysis_type == 'stock' and selected_stock:
            # Single stock risk analysis
            data = fetch_stock_data(selected_stock, start_date, end_date)
            if data is not None and not data.empty:
                risk_analysis = risk_engine.calculate_stock_risk_score(data)
                
                if 'error' in risk_analysis:
                    return html.Div(f"Error: {risk_analysis['error']}")
                
                # Create risk score display
                score = risk_analysis['overall_score']
                category = risk_analysis['risk_category']
                level = risk_analysis['risk_level']
                
                # Color based on risk level
                risk_colors = {
                    'low': 'success',
                    'moderate': 'info',
                    'medium': 'warning',
                    'high': 'danger',
                    'extreme': 'dark'
                }
                
                components = risk_analysis['components']
                
                return dbc.Card([
                    dbc.CardBody([
                        dbc.Row([
                            dbc.Col([
                                html.H4(f"Risk Score: {score}/100", className="mb-2"),
                                html.Badge(level, color=risk_colors.get(category, 'secondary'), className="mb-3")
                            ], md=6),
                            dbc.Col([
                                html.H5("Risk Components", className="mb-2"),
                                html.Ul([
                                    html.Li(f"Volatility: {components['volatility']['score']:.1f} ({components['volatility']['interpretation']})"),
                                    html.Li(f"Drawdown: {components['drawdown']['score']:.1f} ({components['drawdown']['interpretation']})"),
                                    html.Li(f"Liquidity: {components['liquidity']['score']:.1f} ({components['liquidity']['interpretation']})"),
                                    html.Li(f"Market: {components['market']['score']:.1f} ({components['market']['interpretation']})"),
                                    html.Li(f"Momentum: {components['momentum']['score']:.1f} ({components['momentum']['interpretation']})")
                                ])
                            ], md=6)
                        ], className='mb-3'),
                        html.Hr(),
                        html.H5("Recommendations", className="mb-2"),
                        html.Ul([html.Li(rec) for rec in risk_analysis['recommendations']])
                    ])
                ], color=risk_colors.get(category, 'secondary'))
            else:
                return html.Div("Unable to fetch stock data")
        
        elif analysis_type == 'portfolio':
            # Portfolio risk analysis
            portfolio_data = {}
            for symbol in symbol_list:
                data = fetch_stock_data(symbol, start_date, end_date)
                if data is not None and not data.empty:
                    portfolio_data[symbol] = data
            
            if portfolio_data:
                # Simulate holdings (equal weight for demo)
                holdings = {symbol: 100 for symbol in portfolio_data.keys()}
                
                risk_analysis = risk_engine.calculate_portfolio_risk_score(portfolio_data, holdings)
                
                if 'error' in risk_analysis:
                    return html.Div(f"Error: {risk_analysis['error']}")
                
                score = risk_analysis['overall_score']
                category = risk_analysis['risk_category']
                level = risk_analysis['risk_level']
                
                risk_colors = {
                    'low': 'success',
                    'moderate': 'info',
                    'medium': 'warning',
                    'high': 'danger',
                    'extreme': 'dark'
                }
                
                components = risk_analysis['components']
                
                return dbc.Card([
                    dbc.CardBody([
                        dbc.Row([
                            dbc.Col([
                                html.H4(f"Portfolio Risk Score: {score}/100", className="mb-2"),
                                html.Badge(level, color=risk_colors.get(category, 'secondary'), className="mb-3")
                            ], md=6),
                            dbc.Col([
                                html.H5("Portfolio Components", className="mb-2"),
                                html.Ul([
                                    html.Li(f"Volatility: {components['volatility']['score']:.1f} ({components['volatility']['interpretation']})"),
                                    html.Li(f"Drawdown: {components['drawdown']['score']:.1f} ({components['drawdown']['interpretation']})"),
                                    html.Li(f"Concentration: {components['concentration']['score']:.1f} ({components['concentration']['interpretation']})"),
                                    html.Li(f"Correlation: {components['correlation']['score']:.1f} ({components['correlation']['interpretation']})")
                                ])
                            ], md=6)
                        ], className='mb-3'),
                        html.Hr(),
                        html.H5("Stock Risk Scores", className="mb-2"),
                        html.Table([
                            html.Thead([
                                html.Tr([
                                    html.Th("Stock"),
                                    html.Th("Risk Score"),
                                    html.Th("Category")
                                ])
                            ]),
                            html.Tbody([
                                html.Tr([
                                    html.Td(symbol),
                                    html.Td(f"{risk_analysis['stock_risks'][symbol]['overall_score']:.1f}"),
                                    html.Td(risk_analysis['stock_risks'][symbol]['risk_category'])
                                ]) for symbol in risk_analysis['stock_risks']
                            ])
                        ], striped=True, bordered=True, hover=True, dark=True, size='sm'),
                        html.Hr(),
                        html.H5("Recommendations", className="mb-2"),
                        html.Ul([html.Li(rec) for rec in risk_analysis['recommendations']])
                    ])
                ], color=risk_colors.get(category, 'secondary'))
            else:
                return html.Div("Unable to fetch portfolio data")
        
        else:
            return html.Div("Please select a stock for analysis")
    
    except Exception as e:
        return html.Div(f"Error calculating risk score: {str(e)}")


# Portfolio Health Dashboard Callbacks

@app.callback(
    Output('health-dashboard-display', 'children'),
    [Input('health-analysis-type', 'value'),
     Input('health-time-period', 'value')],
    [State('stock-symbols', 'value'),
     State('date-range', 'start_date'),
     State('date-range', 'end_date')]
)
def update_health_dashboard(analysis_type, time_period, symbols, start_date, end_date):
    """Update portfolio health dashboard"""
    if not symbols:
        return html.Div("Please select stocks to analyze")
    
    symbol_list = [s.strip() for s in symbols.split(',')]
    
    try:
        # Calculate adjusted end date based on time period
        end_date_obj = datetime.strptime(end_date, '%Y-%m-%d')
        start_date_obj = end_date_obj - timedelta(days=time_period)
        
        # Fetch portfolio data
        portfolio_data = {}
        for symbol in symbol_list:
            data = fetch_stock_data(symbol, start_date_obj.strftime('%Y-%m-%d'), end_date)
            if data is not None and not data.empty:
                portfolio_data[symbol] = data
        
        if not portfolio_data:
            return html.Div("Unable to fetch portfolio data")
        
        # Simulate holdings (equal weight for demo)
        holdings = {symbol: 100 for symbol in portfolio_data.keys()}
        
        # Calculate portfolio health
        health_analysis = portfolio_health.calculate_portfolio_health(portfolio_data, holdings)
        
        if 'error' in health_analysis:
            return html.Div(f"Error: {health_analysis['error']}")
        
        score = health_analysis['overall_score']
        category = health_analysis['health_category']
        level = health_analysis['health_level']
        
        # Color based on health level
        health_colors = {
            'excellent': 'success',
            'good': 'info',
            'fair': 'warning',
            'poor': 'danger',
            'critical': 'dark'
        }
        
        components = health_analysis['components']
        
        # Create health display based on analysis type
        if analysis_type == 'full':
            return dbc.Card([
                dbc.CardBody([
                    dbc.Row([
                        dbc.Col([
                            html.H4(f"Portfolio Health Score: {score}/100", className="mb-2"),
                            html.Badge(level, color=health_colors.get(category, 'secondary'), className="mb-3")
                        ], md=6),
                        dbc.Col([
                            html.H5("Asset Allocation", className="mb-2"),
                            html.P(f"Equity: {health_analysis['asset_allocation']['equity']}%")
                        ], md=6)
                    ], className='mb-3'),
                    html.Hr(),
                    html.H5("Health Components", className="mb-2"),
                    dbc.Row([
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("Performance", className="card-title"),
                                    html.P(f"Score: {components['performance']['score']:.1f}/100"),
                                    html.P(f"Return: {components['performance']['annualized_return']:.2f}%"),
                                    html.Small(components['performance']['interpretation'], className="text-muted")
                                ])
                            ], color=health_colors.get(category, 'secondary') if components['performance']['score'] > 70 else {})
                        ], md=4),
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("Diversification", className="card-title"),
                                    html.P(f"Score: {components['diversification']['score']:.1f}/100"),
                                    html.P(f"Holdings: {components['diversification']['num_holdings']}"),
                                    html.Small(components['diversification']['interpretation'], className="text-muted")
                                ])
                            ], color=health_colors.get(category, 'secondary') if components['diversification']['score'] > 70 else {})
                        ], md=4),
                        dbc.Col([
                            dbc.Card([
                                dbc.CardBody([
                                    html.H6("Risk-Adjusted", className="card-title"),
                                    html.P(f"Score: {components['risk_adjusted']['score']:.1f}/100"),
                                    html.P(f"Sharpe: {components['risk_adjusted']['sharpe_ratio']:.2f}"),
                                    html.Small(components['risk_adjusted']['interpretation'], className="text-muted")
                                ])
                            ], color=health_colors.get(category, 'secondary') if components['risk_adjusted']['score'] > 70 else {})
                        ], md=4)
                    ], className='mb-3'),
                    html.Hr(),
                    html.H5("Recommendations", className="mb-2"),
                    html.Ul([html.Li(rec) for rec in health_analysis['recommendations']])
                ])
            ], color=health_colors.get(category, 'secondary'))
        
        elif analysis_type == 'performance':
            return dbc.Card([
                dbc.CardBody([
                    html.H4("Performance Health Analysis", className="mb-3"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Annualized Return"),
                            html.H3(f"{components['performance']['annualized_return']:.2f}%", 
                                   className="text-success" if components['performance']['annualized_return'] > 0 else "text-danger")
                        ], md=4),
                        dbc.Col([
                            html.Label("Total Return"),
                            html.H3(f"{components['performance']['total_return']:.2f}%",
                                   className="text-success" if components['performance']['total_return'] > 0 else "text-danger")
                        ], md=4),
                        dbc.Col([
                            html.Label("Excess Return"),
                            html.H3(f"{components['performance']['excess_return']:.2f}%",
                                   className="text-success" if components['performance']['excess_return'] > 0 else "text-danger")
                        ], md=4)
                    ], className='mb-3'),
                    html.Hr(),
                    html.P(components['performance']['interpretation'], className="lead"),
                    html.P(f"Performance Score: {components['performance']['score']:.1f}/100")
                ])
            ], color=health_colors.get(category, 'secondary'))
        
        elif analysis_type == 'diversification':
            weights = components['diversification']['weights']
            return dbc.Card([
                dbc.CardBody([
                    html.H4("Diversification Health Analysis", className="mb-3"),
                    dbc.Row([
                        dbc.Col([
                            html.Label("Number of Holdings"),
                            html.H3(components['diversification']['num_holdings'])
                        ], md=4),
                        dbc.Col([
                            html.Label("HHI Index"),
                            html.H3(f"{components['diversification']['hhi']:.4f}")
                        ], md=4),
                        dbc.Col([
                            html.Label("Diversification Score"),
                            html.H3(f"{components['diversification']['score']:.1f}/100")
                        ], md=4)
                    ], className='mb-3'),
                    html.Hr(),
                    html.H5("Portfolio Weights", className="mb-2"),
                    html.Table([
                        html.Thead([
                            html.Tr([
                                html.Th("Stock"),
                                html.Th("Weight (%)")
                            ])
                        ]),
                        html.Tbody([
                            html.Tr([
                                html.Td(symbol),
                                html.Td(f"{weight * 100:.2f}%")
                            ]) for symbol, weight in weights.items()
                        ])
                    ], striped=True, bordered=True, hover=True, dark=True, size='sm'),
                    html.Hr(),
                    html.P(components['diversification']['interpretation'], className="lead")
                ])
            ], color=health_colors.get(category, 'secondary'))
    
    except Exception as e:
        return html.Div(f"Error calculating portfolio health: {str(e)}")


# Portfolio Tracking Callbacks

@app.callback(
    [Output('portfolio-holdings', 'children'),
     Output('transaction-history', 'children'),
     Output('metric-cagr', 'children'),
     Output('metric-sharpe', 'children'),
     Output('metric-sortino', 'children'),
     Output('metric-drawdown', 'children')],
    [Input('add-tx-btn', 'n_clicks'),
     Input('interval-component', 'n_intervals')],
    [State('tx-symbol', 'value'),
     State('tx-action', 'value'),
     State('tx-quantity', 'value'),
     State('tx-price', 'value'),
     State('tx-asset-type', 'value')]
)
def update_portfolio(n_clicks, n_intervals, symbol, action, quantity, price, asset_type):
    """Update portfolio display and handle new transactions."""
    
    # Add transaction if button clicked and all fields provided
    if n_clicks and n_clicks > 0 and symbol and action and quantity and price:
        try:
            portfolio_tracker.add_transaction(
                symbol=symbol,
                action=action,
                quantity=float(quantity),
                price=float(price),
                asset_type=asset_type
            )
        except Exception as e:
            print(f"Error adding transaction: {e}")
    
    # Get current holdings
    holdings = portfolio_tracker.get_holdings()
    
    # Create holdings table
    if holdings:
        holdings_rows = []
        for symbol, data in holdings.items():
            holdings_rows.append(
                html.Tr([
                    html.Td(symbol),
                    html.Td(f"{data['quantity']:.4f}"),
                    html.Td(f"${data['avg_buy_price']:.2f}"),
                    html.Td(f"${data['total_invested']:.2f}"),
                    html.Td(f"${data['realized_gain_loss']:.2f}"),
                    html.Td(data['asset_type'].capitalize())
                ])
            )
        
        holdings_table = dbc.Table([
            html.Thead([
                html.Tr([
                    html.Th("Symbol"),
                    html.Th("Quantity"),
                    html.Th("Avg Buy Price"),
                    html.Th("Total Invested"),
                    html.Th("Realized Gain/Loss"),
                    html.Th("Type")
                ])
            ]),
            html.Tbody(holdings_rows)
        ], striped=True, bordered=True, hover=True, dark=True, size='sm')
    else:
        holdings_table = html.P("No holdings yet. Add transactions to build your portfolio.", className="text-muted")
    
    # Get transaction history
    transactions = portfolio_tracker.get_transactions()
    
    if transactions:
        tx_rows = []
        for tx in transactions[-10:]:  # Show last 10 transactions
            tx_rows.append(
                html.Tr([
                    html.Td(tx['date']),
                    html.Td(tx['symbol']),
                    html.Td(tx['action'].capitalize()),
                    html.Td(f"{tx['quantity']:.4f}"),
                    html.Td(f"${tx['price']:.2f}"),
                    html.Td(f"${tx['total']:.2f}"),
                    html.Td(tx['asset_type'].capitalize())
                ])
            )
        
        tx_table = dbc.Table([
            html.Thead([
                html.Tr([
                    html.Th("Date"),
                    html.Th("Symbol"),
                    html.Th("Action"),
                    html.Th("Quantity"),
                    html.Th("Price"),
                    html.Th("Total"),
                    html.Th("Type")
                ])
            ]),
            html.Tbody(tx_rows)
        ], striped=True, bordered=True, hover=True, dark=True, size='sm')
    else:
        tx_table = html.P("No transactions yet.", className="text-muted")
    
    # Calculate advanced metrics
    cagr_text = "N/A"
    sharpe_text = "N/A"
    sortino_text = "N/A"
    drawdown_text = "N/A"
    
    if holdings:
        try:
            # Fetch current prices for holdings
            current_prices = {}
            for symbol in holdings.keys():
                try:
                    ticker = yf.Ticker(symbol)
                    info = ticker.info
                    current_prices[symbol] = info.get('currentPrice', 0)
                except:
                    current_prices[symbol] = 0
            
            # Get advanced metrics
            advanced_metrics = portfolio_tracker.get_advanced_metrics(current_prices)
            
            cagr_text = f"{advanced_metrics.get('cagr', 0):.2f}%"
            sharpe_text = f"{advanced_metrics.get('sharpe_ratio', 0):.2f}"
            sortino_text = f"{advanced_metrics.get('sortino_ratio', 0):.2f}"
            drawdown_text = f"{advanced_metrics.get('max_drawdown_pct', 0):.2f}%"
        except Exception as e:
            print(f"Error calculating advanced metrics: {e}")
    
    return holdings_table, tx_table, cagr_text, sharpe_text, sortino_text, drawdown_text


if __name__ == '__main__':
    # For local development
    debug_mode = os.environ.get('DASH_DEBUG', 'False').lower() == 'true'
    port = int(os.environ.get('PORT', 8050))
    app.run_server(debug=debug_mode, port=port)
