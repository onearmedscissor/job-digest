"""Additional job sources. Each function returns a list of job dicts:
source, title, url, company, location, model, date (ISO or ""), category, remote (bool), it (bool: IT-only source/category)."""
import datetime as dt, html, json, re, sys, time
import requests

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8"})

LINKEDIN_Q = ('developer OR software OR programador OR programação OR "back-end" OR backend OR junior OR ".NET" OR "C#" '
              'OR QA OR engineer OR engenheiro OR teste OR testing OR tester OR sistemas OR informação')
LINKEDIN_GERAL_QS = [
    ('ecologia OR natureza OR sustentabilidade OR "economia circular" OR "zero waste" OR ambiental OR florestal '
     'OR jardinagem OR agricultura OR biodiversidade OR "espaços verdes" OR resíduos'),
    ('arte OR museu OR cultura OR biblioteca OR livraria OR editora OR literatura OR jornalismo OR jornalista '
     'OR redator OR tradutor OR fotografia OR teatro'),
    ('secretariado OR secretária OR administrativo OR rececionista OR desporto OR "educação física" '
     'OR "personal trainer" OR treinador OR ginásio OR natação OR pilates OR yoga'),
]
IEFP_CONCELHOS = ["COIMBRA", "CONDEIXA-A-NOVA", "MIRANDA DO CORVO", "PENACOVA", "VILA NOVA DE POIARES", "LOUSÃ", "MEALHADA"]
IEFP_CONCELHOS_50 = IEFP_CONCELHOS + [
    "CANTANHEDE", "MONTEMOR-O-VELHO", "PENELA", "SOURE", "ANADIA", "MORTÁGUA", "GÓIS", "ARGANIL",
    "SANTA COMBA DÃO", "ANSIÃO", "CASTANHEIRA DE PERA", "FIGUEIRÓ DOS VINHOS", "POMBAL", "TÁBUA",
    "OLIVEIRA DO BAIRRO", "MIRA", "FIGUEIRA DA FOZ", "PEDRÓGÃO GRANDE", "ÁGUEDA", "ALVAIÁZERE",
    "PAMPILHOSA DA SERRA", "CARREGAL DO SAL", "TONDELA", "VAGOS", "ÍLHAVO", "OLIVEIRA DO HOSPITAL",
]


def get(url, method="GET", tries=3, **kw):
    for i in range(tries):
        try:
            r = S.request(method, url, timeout=40, **kw)
            if r.status_code == 429:
                time.sleep(10 * (i + 1)); continue
            r.raise_for_status()
            return r
        except Exception as e:
            if i == tries - 1:
                print(f"WARN {method} {url}: {e}", file=sys.stderr)
                return None
            time.sleep(3)


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\xa0", " ")).strip()


def job(source, title, url, company="", location="", model="", date="", category="", remote=False, it=False):
    return dict(source=source, title=clean(title), url=url, company=clean(company), location=clean(location), model=model,
                date=date, category=clean(category), remote=remote, it=it)


# ---------------- LinkedIn (guest job search) ----------------
_LI_HYBRID_RE = re.compile(
    r"\b(hybrid|h[ií]brid[oa]?|on[- ]?site|onsite|presencial(?:mente)?|in[- ]office)\b"
    r"|\b\d+\s*(?:to|-|a)?\s*\d*\s*(?:days?|dias?)\s*(?:a |per |por )?(?:week|semana|month|m[eê]s)?\s*(?:in (?:the )?office|no escrit[oó]rio|presenci)",
    re.I,
)
_LI_REMOTE_RE = re.compile(r"\b(remot[eoa]s?|teletrabalho|work\s+from\s+(?:home|anywhere))\b", re.I)
_LI_STRONG_REMOTE_RE = re.compile(
    r"(?<!\bnot\s)(?<!\bn[ãa]o\s)\b(100%\s*remot[eoa]|fully?\s*remot[eoa]|totalmente\s*remot[eoa]|full[- ]?remot[eoa]"
    r"|remote[- ]?only|regime(?:\s+de\s+trabalho)?\s*:?\s*remot[eoa]|teletrabalho\s*100%)\b",
    re.I,
)


def _linkedin_is_remote(job_id, title, location, cache):
    if _LI_HYBRID_RE.search(title) and not _LI_STRONG_REMOTE_RE.search(title):
        return False
    if job_id in cache:
        return cache[job_id]
    r = get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}") if job_id else None
    time.sleep(1.2)
    if not r:
        res = bool(_LI_REMOTE_RE.search(title + " " + location))
        cache[job_id] = res
        return res
    desc = re.search(r'show-more-less-html__markup[^>]*>(.*?)(?:<button[^>]*show-more-less-html__button|</section>)', r.text, re.S)
    text = title + " " + (clean(desc.group(1)) if desc else "")
    if _LI_HYBRID_RE.search(text) and not _LI_STRONG_REMOTE_RE.search(text):
        res = False
    else:
        res = bool(_LI_REMOTE_RE.search(text))
    cache[job_id] = res
    return res


def linkedin(since, today, profile="it"):
    out, days, remote_cache = [], (today - since).days, {}
    if profile == "geral":
        queries = LINKEDIN_GERAL_QS
        searches = [("Coimbra", {"location": "Coimbra, Portugal", "distance": "35"}, False, 60),
                    ("Remoto", {"location": "Portugal", "f_WT": "2"}, True, 80)]
    else:
        queries = [LINKEDIN_Q]
        searches = [("Coimbra", {"location": "Coimbra, Portugal", "distance": "25"}, False, 100),
                    ("Remoto", {"location": "Portugal", "f_WT": "2"}, True, 200)]
    for q in queries:
        for _, params, remote, limit in searches:
            kw = f"({q}) AND (remote OR remoto OR teletrabalho)" if remote else q
            for start in range(0, limit, 10):
                r = get("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search",
                        params={"keywords": kw, "f_TPR": f"r{days * 86400}", "start": start, **params})
                if not r or "base-card" not in r.text:
                    break
                for card in r.text.split('<li')[1:]:
                    t = re.search(r'base-search-card__title">(.*?)<', card, re.S)
                    u = re.search(r'href="(https://[a-z]+\.linkedin\.com/jobs/view/[^"?]+)', card)
                    if not t or not u:
                        continue
                    c = re.search(r'base-search-card__subtitle">(.*?)</h4>', card, re.S)
                    loc = re.search(r'job-search-card__location">(.*?)<', card, re.S)
                    d = re.search(r'datetime="([\d-]+)"', card)
                    title_s, loc_s = clean(t.group(1)), clean(loc.group(1)) if loc else ""
                    rem = remote
                    if rem and profile == "geral" and not re.search(r"remot|teletrabalho", (title_s + " " + loc_s).lower()):
                        if re.search(r"jardineir|florestal|rececionist|rece[çc][ãa]o|front[- ]?(desk|office)|impress[ãa]o|agr[íi]col|nadador", title_s.lower()):
                            rem = False
                    if rem:
                        jid = re.search(r"-(\d+)$", u.group(1))
                        rem = _linkedin_is_remote(jid.group(1) if jid else "", title_s, loc_s, remote_cache)
                    out.append(job("linkedin.com", title_s, u.group(1), c.group(1) if c else "", loc_s,
                                   "Remoto" if rem else "", d.group(1) if d else "", remote=rem))
                time.sleep(1.5)
    return out


# ---------------- landing.jobs (public API) ----------------
def landingjobs(since, today):
    out = []
    for off in range(0, 1000, 50):
        r = get(f"https://landing.jobs/api/v1/jobs?limit=50&offset={off}")
        data = r.json() if r else []
        if not data:
            break
        for j in data:
            d = (j.get("published_at") or "")[:10]
            if d and d < since.isoformat():
                continue
            locs = ", ".join(l.get("city") or l.get("country_code") or "" for l in j.get("locations") or [])
            out.append(job("landing.jobs", j["title"], j["url"], (j.get("company") or {}).get("name", "") if isinstance(j.get("company"), dict) else "",
                           locs or ("Remoto" if j.get("remote") else ""), "Remoto" if j.get("remote") else "", d,
                           ", ".join(j.get("tags") or []), remote=bool(j.get("remote")), it=True))
    return out


# ---------------- cargadetrabalhos.pt (RSS) ----------------
def cargadetrabalhos(since, today):
    out = []
    r = get("https://cargadetrabalhos.pt/?feed=job_feed")
    if not r:
        return out
    for it in re.split(r"<(?:item|job-list-item)[\s>]", r.text)[1:]:
        f = lambda tag: (re.search(rf"<{tag}>(?:<!\[CDATA\[)?(.*?)(?:\]{{1,2}}>)?</{tag}>", it, re.S) or [None, ""])[1]
        try:
            d = dt.datetime.strptime(" ".join(f("pubDate").split()[:3]), "%d %b %Y").date()
        except ValueError:
            d = None
        if d and d < since:
            continue
        addr, title = f("job_address"), f("title")
        remote = bool(re.search(r"remot|teletrabalho", (addr + " " + title).lower()))
        out.append(job("cargadetrabalhos.pt", title, f("link").strip(), f("company"), addr, "Remoto" if remote else "",
                       d.isoformat() if d else "", f("job_category"), remote=remote))
    return out


# ---------------- tecnojobs.pt ----------------
def tecnojobs(since, today):
    out = []
    for page in range(1, 2):  # site ignores ?page=N (always returns the latest 50)
        r = get(f"http://tecnojobs.pt/default.asp?page={page}")
        if not r:
            break
        h = r.content.decode("latin-1", "replace")
        items = re.findall(r'href="(/\d+/[^"]+/)">([^<]+)</a>.*?Data:</font><font[^>]*>([\d-]+)</font>.*?Local:</font><font[^>]*>([^<]*)</font>'
                           r'.*?Empresa:</font><font[^>]*>(.*?)<br>', h, re.S)
        if not items:
            break
        older = 0
        for href, title, d, loc, comp in items:
            d = dt.datetime.strptime(d, "%d-%m-%Y").date()
            if d < since:
                older += 1; continue
            remote = bool(re.search(r"remot|teletrabalho", (loc + " " + title).lower()))
            out.append(job("tecnojobs.pt", title, "http://tecnojobs.pt" + href, comp, loc, "Remoto" if remote else "",
                           d.isoformat(), remote=remote, it=True))
        if older == len(items):
            break
        time.sleep(1)
    return out


# ---------------- pt.teamlyzer.com ----------------
def _rel_days(s):
    s = s.lower()
    if re.search(r"hoje|hora|minuto|agora", s):
        return 0
    m = re.search(r"(\d+|um|uma)\s+(dia|semana|m[eê]s|ano)", s)
    if not m:
        return 999
    n = 1 if m.group(1) in ("um", "uma") else int(m.group(1))
    return n * {"dia": 1, "semana": 7, "mes": 30, "mês": 30, "ano": 365}[m.group(2)]


def teamlyzer(since, today):
    out, days = [], (today - since).days
    for q, remote in (("address=coimbra", False), ("work_model=remote-first", False)):
        for page in range(1, 10):
            r = get(f"https://pt.teamlyzer.com/companies/jobs?{q}&page={page}")
            if not r:
                break
            cards = r.text.split('class="panel jobcard"')[1:]
            if not cards:
                break
            for c in cards:
                t = re.search(r'jobcard__title-link" href="([^"]+)">(.*?)</a>', c, re.S)
                if not t:
                    continue
                age = re.search(r'jobcard__on-site"[^>]*>([^<]*)', c)
                ago = _rel_days(age.group(1)) if age else 999
                if ago > days:
                    continue
                comp = re.search(r'jobcard__company"[^>]*>(.*?)</a>', c, re.S)
                loc = re.search(r'jobcard__location">(.*?)</span>', c, re.S)
                loc = clean(loc.group(1)) if loc else ""
                rem = bool(re.search(r"regime: remot", loc.lower()))  # "Remote first" is not 100% remote
                out.append(job("teamlyzer.com", t.group(2), "https://pt.teamlyzer.com" + t.group(1), comp.group(1) if comp else "", loc,
                               "Remoto" if rem else "", (today - dt.timedelta(days=ago)).isoformat(), remote=rem, it=True))
            if f"page={page + 1}" not in r.text:
                break
            time.sleep(1)
    return out


# ---------------- Bolsa de Emprego da Ordem dos Engenheiros ----------------
def ordemengenheiros(since, today, profile="it"):
    out, base = [], "https://bolsaemprego.ordemdosengenheiros.pt"
    s = requests.Session(); s.headers.update(S.headers)
    if profile == "geral":
        areas = [("2", "Ambiente"), ("5", "Florestal"), ("1", "Agronómica"), ("12", "Química e Biológica")]
        is_it = False
    else:
        areas = [("7", "Informática")]
        is_it = True
    try:
        for area_id, area_name in areas:
            h = s.post(base + "/pt/procurar-emprego-publico/", data={"areas[]": area_id, "q": ""}, timeout=40).text
            for page in range(1, 20):
                for blk in h.split('class="offer-tablet-desktop"')[1:]:
                    f = lambda cls: (re.search(rf'<div class="{cls}">(.*?)</div>', blk.split('class="offer-details"', 1)[-1], re.S) or [None, ""])[1]
                    u = re.search(r'href="(/pt/procurar-emprego-publico/[^"]+-ref-[^"]+)"', blk)
                    if not u:
                        continue
                    loc, title = clean(f("city")), f("name")
                    remote = bool(re.search(r"remot|teletrabalho", (loc + " " + title).lower()))
                    cat_txt = f"{area_name}; validade " + clean(f("expiration")) if is_it else "validade " + clean(f("expiration"))
                    out.append(job("ordemengenheiros.pt", title, base + u.group(1), f("employer"), loc, "Remoto" if remote else "",
                                   "", cat_txt, remote=remote, it=is_it))
                if f"pagina-{page + 1}/" not in h:
                    break
                h = s.get(f"{base}/pt/procurar-emprego-publico/pagina-{page + 1}/", timeout=40).text
                time.sleep(1)
    except Exception as e:
        print("WARN ordemengenheiros:", e, file=sys.stderr)
    return out


# ---------------- netemprego.com ----------------
def netemprego(since, today):
    out = []
    for q, remote in (("distrito=8", False), ("q=teletrabalho", True), ("q=remoto", True)):
        for page in range(1, 40):
            r = get(f"http://netemprego.com/pesquisa/?{q}&ordem=recentes&pagina={page}")
            if not r:
                break
            cards = r.text.split('<article class="ne-job-card">')[1:]
            if not cards:
                break
            older = 0
            for c in cards:
                d = re.search(r'<time datetime="([\d-]+)"', c)
                t = re.search(r'<h3><a href="([^"]+)">(.*?)</a>', c, re.S)
                if not t:
                    continue
                if d and d.group(1) < since.isoformat():
                    older += 1; continue
                cat = re.search(r'ne-job-meta">\s*<a[^>]*>(.*?)</a>', c, re.S)
                comp = re.search(r'ne-company">\s*(?:<a[^>]*>)?(.*?)(?:</a>)?\s*<span>', c, re.S)
                loc = re.search(r'ne-company">.*?<span>(.*?)</span>', c, re.S)
                out.append(job("netemprego.com", t.group(2), t.group(1), comp.group(1) if comp else "", loc.group(1) if loc else "",
                               "Teletrabalho" if remote else "", d.group(1) if d else "", cat.group(1) if cat else "", remote=remote))
            if older == len(cards):
                break
            time.sleep(1)
    return out


# ---------------- IEFP (iefponline) ----------------
def iefp(since, today, profile="it"):
    out = []
    concelhos = IEFP_CONCELHOS_50 if profile == "geral" else IEFP_CONCELHOS
    queries = [({"concelho_facet": c}, False) for c in concelhos] + [({"prestacao_trabalho": "Teletrabalho"}, True)]
    for extra, remote in queries:
        r = get("https://iefponline.iefp.pt/IEFP/pesquisas/search.do", method="POST",
                data={"cat": "ofertaEmprego", "action": "search", "submissao": "Semana", "resultsPerPage": "200", **extra})
        if not r:
            continue
        for c in r.text.split('<article class="card')[1:]:
            idm = re.search(r"ID:\s*(\d+)", c)
            t = re.search(r'<strong>([^<]+)</strong></div>\s*</div>\s*<div class="card-body', c)
            loc = re.search(r"Localização e Horário</div>\s*<div><strong>(.*?)</strong>", c, re.S)
            mode = re.search(r"Forma de prestação de trabalho</div>\s*<div>\s*(?:<strong>)?([^<]+)", c)
            if not idm or not t:
                continue
            mode = clean(mode.group(1)) if mode else ""
            rem = remote or mode.lower().startswith("teletrabalho")
            out.append(job("iefponline.iefp.pt", t.group(1).title(), f"https://iefponline.iefp.pt/IEFP/pesquisas/detalheOfertas2.do?idOferta={idm.group(1)}",
                           "", clean(loc.group(1)).split("|")[0].strip().title() if loc else "", mode, "", "publicada esta semana", remote=rem))
        time.sleep(1)
    return out


# ---------------- BEP - Bolsa de Emprego Público ----------------
BEP_GERAL_TERMS = (
    "ambiente", "florestal", "ecologia", "sustentabilidade", "jardineiro", "espaços verdes",
    "cultura", "biblioteca", "museu", "arquivo", "comunicação", "secretariado", "administrativo", "desporto",
)


def bep(since, today, profile="it"):
    out, u = [], "https://www.bep.gov.pt/pages/oferta/Oferta_Pesquisa_basica.aspx"
    p = "ctl00$ctl00$FormMasterContentPlaceHolder$ContentPlaceHolder1$"
    terms = BEP_GERAL_TERMS if profile == "geral" else (
        "informática", "sistemas", "software", "programador", "tecnologias de informação", "engenheiro informático"
    )
    for term in terms:
        s = requests.Session(); s.headers.update(S.headers)
        try:
            h = s.get(u, timeout=40).text
            data = dict(re.findall(r'<input[^>]*type="hidden"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', h))
            data.update({p + "txtValor": term, p + "ucSearch": "Pesquisar"})
            h = s.post(u, data=data, timeout=40).text
        except Exception as e:
            print("WARN bep:", e, file=sys.stderr); continue
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", h, re.S):
            cells = [clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) < 9 or not re.match(r"OE\d{6}/\d+", cells[0]):
                continue
            code, _tipo, _vinc, carreira, categoria, distrito, organismo, _hab, limite = cells[:9]
            out.append(job("bep.gov.pt", f"{categoria or carreira} ({code})", f"https://www.bep.gov.pt/pages/oferta/Oferta_Pesquisa_basica.aspx#{code}",
                           organismo, f"{organismo} · {distrito}", "", "", f"{carreira}; pesquisa '{term}'; data limite {limite}"))
            out[-1]["district"] = distrito
        time.sleep(1)
    return out


# ---------------- portalemprego.pt ----------------
def portalemprego(since, today):
    out = []
    for page in range(1, 90):
        r = get(f"https://www.portalemprego.pt/anuncios/emprego/mostrar-20/pagina-{page}/")
        if not r:
            break
        items = re.findall(r'<a class="d-flex" href="([^"]+)"[^>]*>.*?<h5>(.*?)</h5>.*?postedDate">.*?</i>([\d-]+)</span>'
                           r'.*?company">.*?</i>(.*?)</span>.*?city">.*?</i>(.*?)</span>', r.text, re.S)
        if not items:
            break
        older = 0
        for href, title, d, comp, city in items:
            if d < since.isoformat():
                older += 1; continue
            remote = bool(re.search(r"remot|teletrabalho", (city + " " + title).lower()))
            out.append(job("portalemprego.pt", title, "https://www.portalemprego.pt" + href, comp, city, "Remoto" if remote else "", d, remote=remote))
        if older >= len(items) - 3:  # featured offers keep appearing at the top
            break
        time.sleep(1)
    return out


# ---------------- Foundever (RSS) ----------------
def foundever(since, today):
    out = []
    r = get("https://jobs.foundever.com/services/rss/job/?locale=pt_PT&keywords=&location=Portugal")
    if not r:
        return out
    for it in re.split(r"<item[\s>]", r.text)[1:]:
        f = lambda tag: (re.search(rf"<{tag}>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</{tag}>", it, re.S) or [None, ""])[1]
        title = clean(f("title"))
        try:
            d = dt.datetime.strptime(f("pubDate")[5:16], "%d %b %Y").date()
        except ValueError:
            d = None
        if d and d < since:
            continue
        loc = re.search(r"\(([^()]*)\)\s*$", title)
        remote = bool(re.search(r"remot|teletrabalho|work from home|home ?based|casa", title.lower()))
        out.append(job("foundever.com", title, f("link").strip(), "Foundever", loc.group(1) if loc else "Portugal",
                       "Remoto" if remote else "", d.isoformat() if d else "", remote=remote))
    return out


# ---------------- UC Apply (Universidade de Coimbra) ----------------
def ucapply(since, today):
    out = []
    for page in range(1, 20):
        r = get("https://applynext.fw.uc.pt/v1/search", method="POST",
                json={"items": {"pagination": {"current_page": page, "active_limit": 100}, "filters": []}})
        if not r:
            break
        d = r.json()["items"]
        for p in d["items"]:
            if p.get("applications_status") != "open":
                continue
            area = (p.get("area") or {}).get("pt", "")
            sub = (p.get("sub_area") or {}).get("pt", "")
            cat = (p.get("professional_category_key") or p.get("type_key") or "").replace("_", " ")
            out.append(job("apply.uc.pt", f"{p.get('prefix', '')}{p.get('code', '')} — {cat}: {area}" + (f" / {sub}" if sub and sub != "N/A" else ""),
                           f"https://www.apply.uc.pt/procedure/{p['key']}", "Universidade de Coimbra", "Coimbra", "",
                           p.get("publish_date") or "", f"candidaturas até {p.get('applications_end')}"))
        if page >= d["pagination"]["total_pages"]:
            break
    return out


# ---------------- SAPO Emprego (needs a real browser: Chrome via CDP) ----------------
def sapo(since, today, cdp="http://localhost:29229", profile="it"):
    out = []
    try:
        import asyncio
        from playwright.async_api import async_playwright
    except ImportError:
        print("WARN sapo: playwright not installed", file=sys.stderr)
        return out
    urls = SAPO_GERAL_URLS if profile == "geral" else SAPO_URLS

    async def run():
        async with async_playwright() as p:
            b = await p.chromium.connect_over_cdp(cdp)
            ctx = b.contexts[0] if b.contexts else await b.new_context()
            pg = await ctx.new_page()
            for url, remote in urls:
                try:
                    await pg.goto(url, timeout=45000)
                    await pg.wait_for_timeout(6000)
                    h = await pg.content()
                except Exception as e:
                    print("WARN sapo:", url, e, file=sys.stderr); continue
                for art in h.split("<article")[1:]:
                    t = re.search(r'<h3[^>]*>\s*<a[^>]*href="(https://emprego\.sapo\.pt/offers/[^"]+)"[^>]*>(.*?)</a>', art, re.S)
                    if not t:
                        continue
                    comp = re.search(r'class="name"><a[^>]*>(.*?)</a>', art, re.S)
                    loc = re.search(r'class="location">(.*?)</li>', art, re.S)
                    when = re.search(r'class="date">(.*?)</li>', art, re.S)
                    when = clean(when.group(1)) if when else ""
                    ago = _rel_days(when.replace("Últimas 24 horas", "hoje").replace("Últimos", "").replace("Ontem", "1 dia"))
                    if ago != 999 and ago > (today - since).days:
                        continue
                    out.append(job("emprego.sapo.pt", t.group(2), html.unescape(t.group(1)), comp.group(1) if comp else "",
                                   loc.group(1) if loc else "", "Teletrabalho" if remote else "",
                                   (today - dt.timedelta(days=ago)).isoformat() if ago != 999 else "", when, remote=remote))
            await pg.close()

    try:
        asyncio.run(run())
    except Exception as e:
        print("WARN sapo:", e, file=sys.stderr)
    return out


SAPO_URLS = [("https://emprego.sapo.pt/offers?local=coimbra&categoria=informatica-tecnologias", False),
             ("https://emprego.sapo.pt/offers?local=coimbra&categoria=engenharia", False)]
SAPO_GERAL_URLS = [
    ("https://emprego.sapo.pt/offers?local=coimbra", False),
    ("https://emprego.sapo.pt/offers?local=coimbra&categoria=administracao-secretariado", False),
    ("https://emprego.sapo.pt/offers?local=coimbra&categoria=agricultura-florestas-pescas", False),
    ("https://emprego.sapo.pt/offers?local=coimbra&categoria=comunicacao-jornalismo", False),
    ("https://emprego.sapo.pt/offers?local=coimbra&categoria=desporto-lazer", False),
    ("https://emprego.sapo.pt/offers?local=coimbra&categoria=ambiente-ecologia", False),
    ("https://emprego.sapo.pt/offers?local=coimbra&categoria=artes-cultura", False),
    ("https://emprego.sapo.pt/offers?regime=teletrabalho", True),
]


# ---------------- Indeed (needs a real browser: Chrome via CDP) ----------------
INDEED_Q = ("developer OR software OR programador OR backend OR \"back-end\" OR junior OR \".NET\" OR \"C#\" OR QA "
            "OR engineer OR engenheiro OR tester OR testing OR sistemas OR informática")
INDEED_SEARCHES = [({"l": "Coimbra", "radius": "25"}, 10),
                   ({"q": INDEED_Q, "l": "Portugal", "sc": "0kf:attr(DSQF7);"}, 15)]  # DSQF7 = teletrabalho
INDEED_GERAL_Q = ("secretariado OR administrativo OR jornalista OR tradutor OR sustentabilidade OR ambiente "
                  "OR editora OR biblioteca OR desporto OR cultura OR florestal OR jardinagem")
INDEED_GERAL_SEARCHES = [({"l": "Coimbra", "radius": "50"}, 12),
                         ({"q": INDEED_GERAL_Q, "l": "Portugal", "sc": "0kf:attr(DSQF7);"}, 10)]


def indeed(since, today, cdp="http://localhost:29229", profile="it"):
    out, seen = [], set()
    try:
        import asyncio
        from urllib.parse import urlencode
        from playwright.async_api import async_playwright
    except ImportError:
        print("WARN indeed: playwright not installed", file=sys.stderr)
        return out
    days = (today - since).days
    fromage = next((d for d in (1, 3, 7, 14) if d >= days), 14)
    searches = INDEED_GERAL_SEARCHES if profile == "geral" else INDEED_SEARCHES

    async def run():
        async with async_playwright() as p:
            b = await p.chromium.connect_over_cdp(cdp)
            ctx = b.contexts[0] if b.contexts else await b.new_context()
            pg = await ctx.new_page()
            for params, pages in searches:
                search_seen = set()
                for n in range(pages):
                    url = "https://pt.indeed.com/jobs?" + urlencode({**params, "fromage": fromage, "start": 10 * n})
                    try:
                        await pg.goto(url, timeout=45000)
                        await pg.wait_for_timeout(5000)
                        h = await pg.content()
                    except Exception as e:
                        print("WARN indeed:", url, e, file=sys.stderr); break
                    m = re.search(r'window\.mosaic\.providerData\["mosaic-provider-jobcards"\]\s*=\s*(\{.*?\});\s*\n', h, re.S)
                    if not m:
                        break
                    results = json.loads(m.group(1))["metaData"]["mosaicProviderJobCardsModel"]["results"]
                    keys = {r["jobkey"] for r in results if r.get("jobkey")}
                    fresh = keys - search_seen
                    search_seen |= keys
                    new = [r for r in results if r.get("jobkey") and r["jobkey"] not in seen]
                    for r in new:
                        seen.add(r["jobkey"])
                        d = dt.date.fromtimestamp(r["pubDate"] / 1000) if r.get("pubDate") else None
                        if d and d < since:
                            continue
                        rwm = (r.get("remoteWorkModel") or {}).get("type", "")
                        remote = rwm == "REMOTE_ALWAYS" or bool(r.get("remoteLocation"))
                        out.append(job("indeed.com", r.get("displayTitle") or r.get("title", ""),
                                       f"https://pt.indeed.com/viewjob?jk={r['jobkey']}", r.get("company", ""),
                                       r.get("formattedLocation", ""), "Teletrabalho" if remote else "",
                                       d.isoformat() if d else "", r.get("formattedRelativeTime", ""), remote=remote))
                    if not fresh or 'data-testid="pagination-page-next"' not in h:
                        break
                    await pg.wait_for_timeout(2000)
            await pg.close()

    try:
        asyncio.run(run())
    except Exception as e:
        print("WARN indeed:", e, file=sys.stderr)
    return out


# ---------------- Levels.fyi (official MCP server, streamable HTTP; the web job board returns 403) ----------------
LEVELS_MCP = "https://mcp.levels.fyi/"
LEVELS_QUERIES = ["software engineer", "developer", "QA", "IT"]  # anonymous free tier is rate-limited: keep calls few
LEVELS_SEARCHES = [({"locationSlug": "coimbra-prt"}, 2),
                   ({"locationSlug": "portugal", "workArrangements": ["remote"]}, 4)]


def _levels_call(sess, n, method, params):
    r = sess.post(LEVELS_MCP, timeout=60, json={"jsonrpc": "2.0", "id": n, "method": method, "params": params},
                  headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    r.raise_for_status()
    r.encoding = "utf-8"
    data = [l[5:].strip() for l in r.text.splitlines() if l.startswith("data:")]
    return json.loads(data[-1]) if data else r.json()


def levels(since, today):
    out, seen = [], set()
    sess = requests.Session()
    try:
        _levels_call(sess, 0, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                             "clientInfo": {"name": "job-digest", "version": "1"}})
    except Exception as e:
        print("WARN levels:", e, file=sys.stderr)
        return out
    days = max((today - since).days, 1)
    n = 0
    for base, pages in LEVELS_SEARCHES:
        for q in LEVELS_QUERIES:
            offset = None
            for _ in range(pages):
                args = {**base, "query": q, "postedWithinDays": days, "limit": 25, "sortBy": "date_published"}
                if offset:
                    args["offset"] = offset
                n, text = n + 1, ""
                try:
                    res = _levels_call(sess, n, "tools/call", {"name": "search-jobs", "arguments": args})["result"]
                    text = (res.get("content") or [{}])[0].get("text", "")
                    data = res.get("structuredContent") or json.loads(text)
                except Exception as e:
                    print("WARN levels:", q, base, e, text[:200], file=sys.stderr)
                    return out
                for r in data.get("jobs", []):
                    if not r.get("jobId") or r["jobId"] in seen:
                        continue
                    seen.add(r["jobId"])
                    d = (r.get("postedAt") or "")[:10]
                    if d and d < since.isoformat():
                        continue
                    locs = sorted(r.get("locations") or [], key=lambda l: "coimbra" not in l.lower())  # in_area reads the first
                    remote = r.get("workArrangement") == "remote"
                    loc = ", ".join(locs[:3]) + (" …" if len(locs) > 3 else "")
                    out.append(job("levels.fyi", r.get("title", ""), f"https://www.levels.fyi/jobs?jobId={r['jobId']}",
                                   r.get("company", ""), loc, "Remoto" if remote else (r.get("workArrangement") or ""),
                                   d, "", remote=remote))
                offset = data.get("nextOffset")
                if not offset:
                    break
                time.sleep(1)
    return out


# ---------------- alertaemprego.pt ----------------
def alertaemprego(since, today, profile="it"):
    out, seen = [], set()
    regions = [("coimbra", 15), ("aveiro", 6), ("leiria", 6), ("viseu", 6)] if profile == "geral" else [("coimbra", 10)]
    targets = [(f"https://www.alertaemprego.pt/ver-ofertas-empregos/{reg}", pages, False) for reg, pages in regions]
    targets += [
        ("https://www.alertaemprego.pt/ver-ofertas-empregos?job_searcher%5Bquery%5D=teletrabalho", 5, True),
        ("https://www.alertaemprego.pt/ver-ofertas-empregos?job_searcher%5Bquery%5D=remoto", 5, True),
    ]
    for base, max_pages, is_remote in targets:
        sep = "&" if "?" in base else "?"
        for page in range(1, max_pages + 1):
            url = base if page == 1 else f"{base}{sep}p={page}"
            r = get(url)
            if not r:
                break
            cards = r.text.split('<li class="job-listing"')[1:]
            if not cards:
                break
            for c in cards:
                t = re.search(r'<a class="job-title" href="([^"]+)">\s*<h4[^>]*>(.*?)</h4>', c, re.S)
                if not t:
                    continue
                href = "https://www.alertaemprego.pt" + html.unescape(t.group(1)).split("?")[0]
                if href in seen:
                    continue
                seen.add(href)
                comp = re.search(r'<span class="job-company">(.*?)</span>', c, re.S)
                reg = re.search(r'<span class="job-region">(.*?)</span>', c, re.S)
                title = clean(t.group(2))
                loc = clean(reg.group(1)) if reg else ""
                txt = (title + " " + loc).lower()
                hybrid = bool(re.search(r"h[íi]brid|misto|presencial|(?:teletrabalho|remot\w*)[\s(/,-]+parcial|parcialmente\s+remot", txt))
                rem = (not hybrid) and (is_remote or bool(re.search(r"remot|teletrabalho", txt)))
                out.append(job("alertaemprego.pt", title, href, comp.group(1) if comp else "", loc,
                               "Remoto" if rem else "", "", "", remote=rem))
            if f"p={page + 1}" not in r.text:
                break
            time.sleep(0.8)
    return out


# ---------------- expressoemprego.pt ----------------
def expressoemprego(since, today, profile="it"):
    out, seen = [], set()
    urls = ["https://expressoemprego.pt/emprego/ofertas-da-semana"] + [
        f"https://expressoemprego.pt/ofertas-emprego?order=data&page={p}" for p in range(1, 11)
    ]
    for url in urls:
        r = get(url)
        if not r:
            continue
        boxes = r.text.split('resultadosBox')[1:]
        if not boxes:
            continue
        older = 0
        for b in boxes:
            t = re.search(r'<h3[^>]*>\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', b, re.S)
            if not t:
                continue
            href = "https://expressoemprego.pt" + t.group(1)
            if href in seen:
                continue
            comp = re.search(r'<h4[^>]*>(.*?)</h4>', b, re.S)
            meta = re.search(r'(\d{2})\.(\d{2})\.(\d{4})\s*<span[^>]*>\|</span>\s*([^<]+)', b, re.S)
            d = dt.date(int(meta.group(3)), int(meta.group(2)), int(meta.group(1))) if meta else None
            if d and d < since:
                older += 1
                continue
            seen.add(href)
            loc = clean(meta.group(4)).strip(" ,") if meta else ""
            title = clean(t.group(2))
            txt = (title + " " + loc).lower()
            hybrid = bool(re.search(r"h[íi]brid|misto|presencial|(?:teletrabalho|remot\w*)[\s(/,-]+parcial|parcialmente\s+remot", txt))
            rem = (not hybrid) and bool(re.search(r"remot|teletrabalho", txt))
            out.append(job("expressoemprego.pt", title, href, comp.group(1) if comp else "", loc,
                           "Remoto" if rem else "", d.isoformat() if d else "", remote=rem))
        if older == len(boxes) and "page=" in url:
            break
        time.sleep(0.8)
    return out
