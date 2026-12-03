"""Local, dependency-free presentation for the operator workspace."""
from pathlib import Path
import base64

INK, SECONDARY, MUTED = '#202923', '#46534b', '#637067'
GROUND, SURFACE, EDGE, GRID = '#f5f6f4', '#ffffff', '#dce1db', '#e9ece7'
ACCENT, ACCENT_DEEP, ACCENT_PALE, WARM = '#42694f', '#294b35', '#edf3ed', '#976125'
FORECAST, BAND, ACTUAL, BASELINE = ACCENT, 'rgba(66,105,79,0.12)', '#242a26', '#aa7941'
CAPACITY_STEPS = ['#e0e8dc', '#b3c9ae', '#7b9e78', '#527b54', '#365b3d', '#203e2d']
UNAVAILABLE = '#eef0ec'
STATUS = {'full': ('#edf4ee', '#2e583c', '#d0e0d1', 'Inputs complete'),
          'fallback': ('#faf3e7', '#77501d', '#e7d8bd', 'Fallback in use'),
          'unavailable': ('#f8eded', '#873c38', '#e7cdca', 'No forecast')}
NEGATIVE, OVER_FILL, OVER_TEXT = '#a83f35', '#edcf8d', '#5d451d'
PLAIN = dict(plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
             font=dict(color=INK, family='Segoe UI, Helvetica Neue, Arial, sans-serif', size=14))
NO_TOOLBAR = {'displayModeBar': False}
LOGO_MARK = (Path(__file__).parent / "assets" / "logo.svg").read_text(encoding="utf-8")
LOGO_URI = "data:image/svg+xml;base64," + base64.b64encode(LOGO_MARK.encode()).decode()
LOGO = f'<div class="wordmark"><span class="brand-symbol" aria-hidden="true"><img src="{LOGO_URI}" width="40" height="40" alt="" /></span><span>Lebanon Energy</span></div>'
HERO_URI = "data:image/png;base64," + base64.b64encode((Path(__file__).parent / "assets" / "building-energy.png").read_bytes()).decode()
CSS = """<style>
:root{color-scheme:light}
html,body,.stApp,.stApp p,.stApp label,.stApp input,.stApp button,.stApp td{font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif}
.stApp{background:#f5f6f4;color:#202923}
[data-testid="stHeader"]{background:#f5f6f4}
.block-container{max-width:1380px;padding:4.8rem 3rem 4rem}
h1{font-family:'Segoe UI','Helvetica Neue',Arial,sans-serif!important;font-size:2rem!important;font-weight:600!important;letter-spacing:-.04em!important;line-height:1.15!important;color:#202923!important;padding:0!important}
h3{font-size:1.1rem!important;font-weight:600!important;letter-spacing:-.015em!important;color:#202923!important;padding:0!important}
.stApp [data-testid="stIconMaterial"],.stApp span[class*="material"]{font-family:'Material Symbols Rounded'!important}
[data-testid="stSidebar"]{border-right:1px solid #dce1db;min-width:245px;background:#fff}
[data-testid="stSidebar"]>div:first-child{background:#fff}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label,[data-testid="stSidebar"] span{color:#344039}
[data-testid="stSidebar"] hr{margin:1.4rem 0;border-color:#e4e8e2}
.brand{padding:.3rem 0 1.5rem;margin-bottom:1.4rem;border-bottom:1px solid #dce1db}
.wordmark{display:flex;gap:12px;align-items:center;font-size:17px;font-weight:650;letter-spacing:-.025em;color:#202923}
.wordmark small{display:block;font-size:12px;color:#637067;font-weight:400;letter-spacing:0;margin-top:3px}
.brand-symbol{display:grid;place-items:center;background:#294b35;color:#fff!important;width:40px;height:40px;font:15px Georgia,serif;border-radius:4px}
.brand-symbol{background:transparent;flex-shrink:0}.brand-symbol svg{width:40px;height:40px;display:block}.brand-caption{display:none}
.navhead{font-size:13px;font-weight:600;color:#637067;margin:.75rem 0 .5rem}
[class*="st-key-nav_"] [data-testid="stRadioGroup"]{gap:4px}
[class*="st-key-nav_"] [data-testid="stRadioOption"]{padding:9px 12px;border-radius:4px;width:100%;margin:0}
[class*="st-key-nav_"] [data-testid="stRadioOption"]>span:first-child{display:none}
[class*="st-key-nav_"] [data-testid="stRadioOption"] p{font-size:15px!important;color:#46534b}
[class*="st-key-nav_"] [data-testid="stRadioOption"]:has(input:checked){background:#edf3ed;box-shadow:inset 3px 0 #42694f}
[class*="st-key-nav_"] [data-testid="stRadioOption"]:has(input:checked) p{color:#294b35!important;font-weight:600}
[class*="st-key-nav_"] [data-testid="stRadioOption"]:hover{background:#f2f5f0}
[class*="st-key-nav_"] [data-testid="stRadioOption"]:has(input:focus-visible){outline:2px solid #42694f;outline-offset:2px}
.eyebrow{font-size:13px;color:#637067;margin:0 0 .7rem}
.finding{font-size:16px;line-height:1.65;color:#46534b;margin:.6rem 0 1.5rem;max-width:65rem}
.finding b{font-weight:600;color:#202923}
.stamp{font-size:13px;color:#637067;text-align:right;line-height:1.6}
.pill{display:inline-block;font-size:13px;padding:2px 9px;border:1px solid;border-radius:4px;margin-bottom:6px;font-weight:500;white-space:nowrap}
[class*="st-key-card"]{background:#fff;border:1px solid #dce1db!important;border-radius:6px!important;box-shadow:none!important;padding:4px 5px}
[class*="st-key-card"] h3{border:0!important;padding-left:0!important}
.kpis{display:grid;border:1px solid #dce1db;border-radius:6px;background:#fff;margin:0 0 1.5rem;overflow:hidden}
.kpis>div{padding:20px 22px;border-left:1px solid #e4e8e2;min-width:0}
.kpis>div:first-child{border-left:0}
.kpis .lead{background:#f0f5ee}
.kpis .label{font-size:14px;color:#46534b;margin-bottom:10px}
.kpis .value{font-size:30px;line-height:1.2;color:#202923;font-weight:450;letter-spacing:-.045em;font-variant-numeric:tabular-nums;white-space:nowrap}
.kpis .lead .value{color:#294b35}
.kpis .unit{font-size:15px;color:#637067;margin-left:5px;font-weight:400;letter-spacing:0}
.kpis .note{font-size:13px;color:#637067;line-height:1.5;margin-top:7px}
.kpis .bad .value{color:#a83f35}
.cardnote{font-size:14px;color:#637067;line-height:1.6;margin:0 0 .8rem}
.legend{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:13px;color:#46534b;padding:.5rem 0 .5rem 52px}
.legend span{white-space:nowrap}.legend .dim{color:#637067}
.legend i,.plan td i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}
.plan{width:100%;border-collapse:collapse;font-size:14px;margin-top:10px}
.plan th{text-align:left;font-weight:500;color:#637067;font-size:13px;padding:0 0 12px}
.plan td{padding:12px 0;border-top:1px solid #e4e8e2;font-variant-numeric:tabular-nums;white-space:nowrap}
.plan .num{text-align:right}.plan .run{font-weight:600}.plan .dim{color:#637067}
.notice{display:flex;gap:12px;align-items:baseline;border:1px solid;border-radius:5px;padding:12px 15px;font-size:14px;line-height:1.6;margin-bottom:18px}
.notice .tag{font-weight:600;white-space:nowrap}
.why{font-size:14px;width:100%;color:#202923}.why td{padding:9px 0;vertical-align:baseline}
.why .kw{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums;padding-left:16px;font-weight:600}
.why .pos{color:#42694f}.why .neg{color:#976125}.why .dim{color:#637067}.why .total td{border-top:1px solid #dce1db;padding-top:12px}
.stButton>button,.stDownloadButton>button{border-radius:5px;min-height:42px;font-weight:500}
.stButton>button[kind="primary"]{background:#294b35;border-color:#294b35;color:#fff}
.stButton>button[kind="primary"]:hover{background:#42694f;border-color:#42694f}
[data-testid="stExpander"]{border:1px solid #dce1db;border-radius:5px;background:#fff}
[data-testid="stFileUploader"] section{border:1px dashed #a3b49f;border-radius:5px;background:#f7f9f5;padding:1.3rem}
[data-testid="stDataFrame"]{border:1px solid #dce1db;border-radius:5px;overflow:hidden}
[data-testid="stAlert"]{border-radius:5px;font-size:14px}
@media(max-width:1100px){.block-container{padding:4.5rem 1.4rem 3rem}.kpis>div{padding:16px}.kpis .value{font-size:27px}}
@media(max-width:800px){h1{font-size:1.9rem!important}.kpis{grid-template-columns:1fr 1fr!important}.kpis>div:nth-child(odd){border-left:0}.kpis>div:nth-child(n+3){border-top:1px solid #e4e8e2}.stamp{text-align:left}.legend{padding-left:0}.finding{margin-bottom:1rem}}
@media(max-width:480px){.block-container{padding:4.2rem .85rem 2rem}.kpis>div{padding:14px 12px}.kpis .value{font-size:24px}.notice{display:block}.notice .tag{display:block;margin-bottom:5px}}

/* Workspace hierarchy and product entrance */
.app-masthead{display:flex;align-items:center;justify-content:space-between;margin:0 0 30px;padding:0 0 18px;border-bottom:1px solid #dce1db;gap:12px}
.app-masthead>div{display:flex;align-items:center;gap:10px;font-weight:650;font-size:17px;color:#294b35}.app-masthead img{display:block}.masthead-note{font-size:12px;color:#637067}
.home-hero{display:grid;grid-template-columns:1.15fr 1fr;min-height:365px;background:#203e2d;border-radius:12px;overflow:hidden;margin:0 0 26px}
.hero-copy{padding:40px 34px;display:flex;flex-direction:column;justify-content:center}
.hero-kicker{font-size:10px;letter-spacing:.12em;color:#c7d5c4;margin-bottom:24px}
.home-hero h1{color:#fff!important;font-size:clamp(30px,3.5vw,48px)!important;line-height:1.13!important;letter-spacing:-.045em!important}
.hero-copy p{color:#d9e3d6;font-size:16px;line-height:1.7;margin:22px 0 25px;max-width:420px}
.hero-foot{color:#d5e0d1;font-size:12px}.hero-foot span{padding:0 9px;color:#7f9a7c}
.hero-image{position:relative;min-height:365px}.hero-image img{position:absolute;width:100%;height:100%;object-fit:cover;object-position:center 65%}.hero-image>span{position:absolute;bottom:10px;right:10px;font-size:9px;color:#fff;background:#203e2da8;padding:3px 6px;border-radius:3px}
.entry-number{font-size:11px;letter-spacing:.08em;color:#637067}
.st-key-home-demo,.st-key-home-upload{background:#fff;border-radius:9px;padding:23px!important;border:1px solid #dce1db}
.st-key-home-demo h3,.st-key-home-upload h3{font-size:20px!important;margin-top:12px!important;margin-bottom:14px!important}
.st-key-home-demo p,.st-key-home-upload p{line-height:1.65}.st-key-home-demo button,.st-key-home-upload button{margin-top:8px}
.home-process{display:grid;grid-template-columns:repeat(3,1fr);gap:24px;margin:34px 0 10px;padding-top:26px;border-top:1px solid #dce1db}
.home-process strong{display:block;font-size:14px;font-weight:600;color:#294b35;margin-bottom:8px}.home-process span{font-size:13px;color:#637067;line-height:1.6}
[data-testid="stTabs"] [role="tablist"]{gap:22px;border-bottom:1px solid #dce1db;margin:6px 0 20px}
[data-testid="stTabs"] [role="tab"]{padding:12px 0;font-weight:500;color:#637067;font-size:14px}
[data-testid="stTabs"] [role="tab"][aria-selected="true"]{color:#294b35;font-weight:650}
.kpis{border-radius:9px;margin-top:15px}.kpis .lead{background:#edf3e9}.kpis .value{font-weight:500}
[data-testid="stSidebar"]{min-width:236px!important;max-width:236px!important}
[data-testid="stSidebar"] .brand{padding-bottom:24px;margin-bottom:24px}
@media(max-width:1050px){.hero-copy{padding:28px 24px}.hero-kicker{font-size:9px}.home-hero{grid-template-columns:1.3fr 1fr}.home-hero h1{font-size:32px!important}.hero-copy p{font-size:14px}}
@media(max-width:760px){.home-hero{grid-template-columns:1fr}.hero-image{min-height:210px;max-height:210px}.hero-copy{padding:28px}.home-hero h1{font-size:34px!important}.home-process{grid-template-columns:1fr;gap:20px}.masthead-note{display:none}}

@media(max-width:1100px){
[data-testid="stHorizontalBlock"]:has(.st-key-card-strip),[data-testid="stHorizontalBlock"]:has(.st-key-card-site-strip){flex-wrap:wrap}
[data-testid="stHorizontalBlock"]:has(.st-key-card-strip)>[data-testid="stColumn"],[data-testid="stHorizontalBlock"]:has(.st-key-card-site-strip)>[data-testid="stColumn"]{width:100%!important;flex:1 1 100%!important;min-width:100%!important}
}
.st-key-card-plan,.st-key-card-site-plan{overflow-x:auto}
</style>"""
