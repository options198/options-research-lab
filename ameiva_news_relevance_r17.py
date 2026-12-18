"""Conservative title-level issuer attribution; vendor association is not event evidence."""
import re,unicodedata
ALIASES={
 "AAPL":("apple",),"ADBE":("adobe",),"ADI":("analog devices",),"ALAB":("astera labs",),
 "AMAT":("applied materials",),"AMD":("advanced micro devices",),"AMZN":("amazon",),
 "ANET":("arista networks",),"APP":("applovin",),"ARM":("arm holdings","arm stock","arm shares"),
 "ASML":("asml",),"AVGO":("broadcom",),"CIFR":("cipher digital","cipher mining"),
 "CRDO":("credo technology","credo"),"CRM":("salesforce",),"CRWD":("crowdstrike",),
 "CRWV":("coreweave",),"DDOG":("datadog",),"DELL":("dell",),"FTNT":("fortinet",),
 "GOOGL":("alphabet","google"),"HPE":("hewlett packard enterprise",),"IBM":("ibm",),
 "INTC":("intel",),"IREN":("iren",),"JBL":("jabil",),"KLAC":("kla corporation",),
 "LRCX":("lam research",),"MCHP":("microchip technology",),"META":("meta platforms","meta stock","meta shares","meta's"),
 "MRVL":("marvell",),"MSFT":("microsoft",),"MU":("micron",),"NBIS":("nebius",),
 "NET":("cloudflare",),"NOW":("servicenow",),"NVDA":("nvidia",),"NXPI":("nxp semiconductors",),
 "ON":("on semiconductor","onsemi"),"ORCL":("oracle",),"PANW":("palo alto networks",),
 "PLTR":("palantir",),"QCOM":("qualcomm",),"SMCI":("super micro computer","supermicro"),
 "SNDK":("sandisk",),"SNOW":("snowflake",),"TER":("teradyne",),"TSLA":("tesla",),
 "TSM":("taiwan semiconductor","tsmc"),"TXN":("texas instruments",),"VRT":("vertiv",),
 "WULF":("terawulf",),"ZS":("zscaler",),"SPY":("s&p 500",),"QQQ":("nasdaq 100","nasdaq-100","invesco qqq"),
 "SMH":("vaneck semiconductor etf",),"SOXX":("ishares semiconductor etf",),
 "DIA":("dow jones industrial average",),"IWM":("russell 2000",),"XLK":("technology select sector spdr",),
}
AMBIGUOUS={"A","ON","NOW","NET","APP","ARM","MU","META","TER","JBL","DIA"}
def clean(value):
    return " ".join(unicodedata.normalize("NFKC",value).casefold().replace("’","'").split())

def mentions(title,symbol):
    if not isinstance(title,str) or not isinstance(symbol,str):return False
    symbol=symbol.upper();t=clean(title)
    if symbol=="MU" and re.search(r"(?<![\w.])MU\s+(?:Q[1-4]\b|[Ee]arnings\b|[Ss]tock\b|[Ss]hares\b)",title):return True
    if any(re.search(r"(?<!\w)"+re.escape(clean(a))+r"(?!\w)",t) for a in ALIASES.get(symbol,())):return True
    if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,5}",symbol):return False
    if re.search(r"\$"+re.escape(symbol)+r"(?![\w.])|\("+re.escape(symbol)+r"\)",title):return True
    return symbol not in AMBIGUOUS and bool(re.search(r"(?<![\w.])"+re.escape(symbol)+r"(?![\w.])",title))

def aggregate(symbols):
    """One article card per normalized headline; retain all title-matched issuers."""
    result={}
    for symbol,view in sorted(symbols.items()):
        for r in view.get("news",[]):
            k=clean(r["title"])
            if k not in result:
                result[k]=dict(r,symbols=[symbol])
            else:
                old=result[k];names=sorted(set(old["symbols"]+[symbol]))
                # Keep earliest reported publication time, not a newer duplicate timestamp.
                if r["published_at"]<old["published_at"]:result[k]=dict(r,symbols=names)
                else:old["symbols"]=names
    return sorted(result.values(),key=lambda r:(r["research_priority"],r["published_at"]),reverse=True)
