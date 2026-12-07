# Historical replay excerpt
Source: Chen, S. (2017). Beijing Multi-Site Air Quality [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5RK5G. Licence: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/.

The extraction script chooses the first complete 48-hour sequence at Aotizhongxin, Changping and Dingling independently. Each row carries its station identity and original local timestamp. Verify the rows before comparing different stations by calendar time. PM2.5 and PM10 are archived hourly concentrations in µg/m³. TEMP and DEWP are matched meteorological observations in °C. Relative humidity is estimated from temperature and dew point using 100 exp(17.625 Td/(243.04+Td) - 17.625 T/(243.04+T)). The derived humidity is explicitly identified in the source label. Missing observations break a candidate sequence. No missing value is imputed.

Rebuild: python -m app.extract_history path/to/uci-outer.zip. For the local API specify replay="beijing_hourly", devices=3, duration=45, tick_seconds=0.1. Each 100 ms then represents one historical hour. Published synthetic comparison trials retain replay=null.
