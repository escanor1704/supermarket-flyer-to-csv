# ingest.py (stage 1 of 8) - downloads this week's flyers, every store into its own folder
#
# How it works:
#   Kaufland, Netto, Lidl and Penny -> data/flyers/<store>/<store>_2026-W47.pdf
#   Penny: put your Penny market's number into PENNY_MARKET below. To find it: open penny.de, choose your market,
#          press F12 -> "Network", type market_ in the filter, reload the page -> the number after "market_"
#   python pipeline/ingest.py       the week of tomorrow (on Sunday = next week); a flyer that is already there is skipped
#   python pipeline/ingest.py 46    week 46, always downloaded again
#   A store that fails shows up in the SUMMARY - the run goes on with the flyers you already have.
#
# Tried and tuned:
#   - Kaufland and Lidl use the same flyer system (leaflets.schwarz) -> its data address gives the PDF link for both
#   - the Lidl flyer name ends with a random code, so it can't be guessed -> it is looked up in Lidl's flyer list first
#   - REWE is on hold
#   - Penny's flyer link has a new catalog number every week (.../catalogs/1432862/4/...) -> it is looked up in
#     your market's data on penny.de first; the PDF tells its own week ("KW 49 vom 30.11. – 5.12.2026")
#   - PENNY_MARKET was empty, so only the fixed week-49 link was tried -> week 50 failed;
#     now the market number is set, so the flyer link is looked up fresh every week
#   - week 51: Kaufland's flyer got a name with a random code (prospekt-13-12-2026-19-12-2026-e8f93e) and the old
#     address DE_de_KDZ1_4410_D51 said "no data" -> the PDF link is looked up in Kaufland's list for store 4410 first
#   - week 51: Lidl's list for all of Germany (region 0) had no flyer of this week any more -> the list of the
#     Magdeburg region (19) is asked first

import os
import re
import sys
import datetime
import urllib.request
import urllib.error
import urllib.parse
import pymupdf
import storage

# the flyer addresses of every store; {week} is filled in (46). The addresses are tried one after another.
STORES = {
    "kaufland": [
        # the data address behind the flyer page (Kaufland's flyer system, the same one Lidl uses)
        "https://endpoints.leaflets.schwarz/v4/flyer?flyer_identifier=DE_de_KDZ1_4410_D{week}&region_id=0&region_code=0",
        # the flyer page itself (Magdeburg edition 4410 = the same flyer for all 4 Kaufland stores in Magdeburg)
        "https://leaflets.kaufland.com/de-DE/DE_de_KDZ1_4410_D{week}/ar/4410",
    ],
    "netto": [
        # the flyer page (your store: 5217)
        "https://wochenprospekt.netto-online.de/hz{week}_cosb/?storeid=5217",
    ],
    "lidl": [
        # {name} = this week's Lidl flyer name, e.g. aktionsprospekt-09-11-2026-14-11-2026-de787e (looked up first, see LIDL_LISTS)
        # the data address behind the flyer page (same flyer system as Kaufland) - its answer contains the PDF link
        "https://endpoints.leaflets.schwarz/v4/flyer?flyer_identifier={name}&region_id=0",
        # the flyer page itself
        "https://www.lidl.de/l/prospekte/{name}/ar/0",
    ],
    "penny": [],          # Penny: the link is looked up in your market's data, see find_penny_flyer()
}
# Lidl's flyer name ends with a random code ("...-de787e"), so it can not be guessed like Kaufland's week number.
# It is looked up in Lidl's lists of all current flyers (tried one after another):
LIDL_LISTS = [
    "https://endpoints.leaflets.schwarz/v4/overview/?region_id=19&client_locale=lidl/de-DE",  # Magdeburg (region 19)
    "https://endpoints.leaflets.schwarz/v4/overview/?region_id=0&client_locale=lidl/de-DE",   # all of Germany (worked until week 50)
    "https://www.lidl.de/c/online-prospekte/s10005610",                                       # Lidl's "Online-Prospekte" page
]
# Kaufland's flyer name has a random code since week 51 ("prospekt-13-12-2026-19-12-2026-e8f93e"), so it can not be
# guessed any more. Kaufland's list of the flyers of your store (4410 = Magdeburg) has the PDF links:
KAUFLAND_LIST = "https://endpoints.leaflets.schwarz/v4/overview/?region_id=4410&client_locale=kaufland/de-DE"
BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"}


def download(url, show_errors=True):
    """get one web address -> its content (None if it fails; the reason is printed)"""
    try:
        request = urllib.request.Request(url, headers=BROWSER)
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as error:
        if show_errors:
            print("   ->", error.code, error.reason, "(403 = not allowed, 404 = not there, maybe not published yet)")
    except Exception as error:
        if show_errors:
            print("   -> failed:", error)
    return None


def find_pdf_links(content, page_url):
    """every web address ending in .pdf inside a page or data file
    (full links "https://.../x.pdf" and short links "/100989/.../x.pdf", which belong to the page's website)"""
    text = content.decode("utf-8", errors="ignore")
    text = text.replace("\\/", "/").replace("\\u0026", "&").replace("&amp;", "&")   # how pages write / and &
    links = []
    for link in re.findall(r"https?://[^\"'\s<>]+?\.pdf(?:\?[^\"'\s<>]*)?", text):
        if link not in links:
            links.append(link)
    for short in re.findall(r"[\"'(=](/[^\"'\s<>()]+?\.pdf(?:\?[^\"'\s<>]*)?)", text):
        link = urllib.parse.urljoin(page_url, short)     # "/100989/..." -> "https://wochenprospekt.netto-online.de/100989/..."
        if link not in links:
            links.append(link)
    return links


def get_pdf(addresses, log_name):
    """try the addresses one after another: the address itself may be the PDF, or a page with PDF links on it
    -> the PDF (or None; then the answers are saved in logs/ so Claude can look at them)"""
    answers = []
    for url in addresses:
        print("   trying", url)
        content = download(url)
        if content is None:
            continue
        if content[:4] == b"%PDF":                         # every real PDF file starts with %PDF
            return content
        answers.append(content)
        links = find_pdf_links(content, url)
        print("   -> answer received,", len(links), "PDF link(s) found")
        for link in links:
            print("      downloading", link)
            pdf = download(link)
            if pdf is not None and pdf[:4] == b"%PDF":
                return pdf
    os.makedirs("logs", exist_ok=True)
    for number in range(len(answers)):
        with open("logs/" + log_name + "_" + str(number + 1) + ".txt", "wb") as file:
            file.write(answers[number])
    if answers:
        print("   -> no PDF found; the answers are saved in logs/" + log_name + "_*.txt (send them to Claude)")
    return None


def find_kaufland_link(year, week_number):
    """look up this week's Kaufland PDF in Kaufland's flyer list of your store
    '.../Prospekt-13-12-2026-19-12-2026-00.pdf' -> its LAST day (19.12.2026) must be in the week we want
    (the last day, because Kaufland's flyer can start on the Sunday before the week) -> the PDF link (or None)"""
    print("   looking for the flyer in", KAUFLAND_LIST)
    content = download(KAUFLAND_LIST)
    if content is None:
        return None
    found = []
    for link in find_pdf_links(content, KAUFLAND_LIST):
        match = re.search(r"/(Prospekt|Kaufland)-\d\d-\d\d-\d{4}-(\d\d)-(\d\d)-(\d{4})-\d+\.pdf", link)
        if match is None:
            continue                                   # other flyers ("Entdecke tolle Geschenkideen", ...)
        try:
            last_day = datetime.date(int(match.group(4)), int(match.group(3)), int(match.group(2)))
        except ValueError:                             # not a real date -> ignore it
            continue
        last_year, last_week, last_weekday = last_day.isocalendar()
        if last_year == year and last_week == week_number:
            found.append((match.group(1) != "Prospekt", link))    # the normal "Prospekt" before a special one
    if not found:
        os.makedirs("logs", exist_ok=True)
        with open("logs/ingest_kaufland_list_1.txt", "wb") as file:
            file.write(content)
        print("   -> no Kaufland flyer for this week in the list (maybe not published yet)")
        print("   -> the list is saved in logs/ingest_kaufland_list_1.txt (send it to Claude)")
        return None
    link = sorted(found)[0][1]
    print("   -> found:", link)
    return link


def find_lidl_name(year, week_number):
    """look up this week's Lidl flyer name in Lidl's flyer lists
    'aktionsprospekt-09-11-2026-14-11-2026-de787e' -> its first day (09.11.2026) must be in the week we want
    -> the name (or None; then the lists are saved in logs/ so Claude can look at them)"""
    answers = []
    for url in LIDL_LISTS:
        print("   looking for the flyer name in", url)
        content = download(url)
        if content is None:
            continue
        answers.append(content)
        text = content.decode("utf-8", errors="ignore")
        for found in re.finditer(r"aktionsprospekt-(\d\d)-(\d\d)-(\d{4})-\d\d-\d\d-\d{4}(-[0-9a-z]+)?", text):
            try:
                first_day = datetime.date(int(found.group(3)), int(found.group(2)), int(found.group(1)))
            except ValueError:                                # not a real date -> ignore it
                continue
            first_year, first_week, first_weekday = first_day.isocalendar()
            if first_year == year and first_week == week_number:
                print("   -> found:", found.group(0))
                return found.group(0)
    os.makedirs("logs", exist_ok=True)
    for number in range(len(answers)):
        with open("logs/ingest_lidl_list_" + str(number + 1) + ".txt", "wb") as file:
            file.write(answers[number])
    print("   -> no Lidl flyer for this week in the lists (maybe not published yet)")
    if answers:
        print("   -> the lists are saved in logs/ingest_lidl_list_*.txt (send them to Claude)")
    return None


# Penny's flyer link has a new catalog number every week: .../frontend/catalogs/1432862/4/pdf/complete.pdf
# The number is in your Penny market's data on penny.de ("flippingBookURL" = this week, "nextWeekFlippingBookURL" = next week)
PENNY_MARKET = "4030335"  # Penny Am Neustaedter Bahnhof, Luebecker Str. 130 D, 39124 Magdeburg
PENNY_MARKET_DATA = "https://www.penny.de/.rest/market/markets/market_{market}"
PENNY_PDF = "https://penny-publish.blaetterkatalog.de/frontend/catalogs/{catalog}/{version}/pdf/complete.pdf"
PENNY_LINK = ""           # a fixed link of one week, only for trying an old week by hand (empty = not used)


def penny_pdf_week(pdf_content):
    """the week printed on page 1 of a Penny flyer: 'KW 49 vom 30.11. – 5.12.2026' -> (2026, 49)  (None if not found)"""
    try:
        pdf = pymupdf.open(stream=pdf_content, filetype="pdf")
        text = pdf[0].get_text().replace(" ", " ") if pdf.page_count > 0 else ""
        pdf.close()
    except Exception:
        return None
    match = re.search(r"KW\s*\d{1,2}\s+vom\s+\d{1,2}\.\d{1,2}\.\s*[–-]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    if match is None:
        return None
    year, week_number, weekday = datetime.date(int(match.group(3)), int(match.group(2)), int(match.group(1))).isocalendar()
    return year, week_number


def find_penny_flyer(year, week_number):
    """Penny: your market's data -> this week's and next week's catalog numbers -> the PDF of the week we want.
    PENNY_LINK (one week's link) is tried last. -> the PDF (or None; then your market's data is saved in logs/)"""
    links = []
    content = None
    if PENNY_MARKET:
        url = PENNY_MARKET_DATA.format(market=PENNY_MARKET)
        print("   looking for the flyer number in", url)
        content = download(url)
        if content is not None:
            text = content.decode("utf-8", errors="ignore").replace("\\/", "/")
            links = re.findall(r'"(?:nextWeek)?[Ff]lippingBookURL"\s*:\s*"([^"]+)"', text)
            print("   ->", len(links), "flyer link(s) found")
    else:
        print("   PENNY_MARKET is empty -> only PENNY_LINK is tried (put your market's number in pipeline/ingest.py)")
    if PENNY_LINK:
        links.append(PENNY_LINK)

    for link in links:
        # '.../catalogs/1432862/4/...' has the number AND the version; else the number at the end ('...=1432862')
        found = re.search(r"/catalogs/(\d+)/(\d+)", link)
        if found:
            catalog, versions = found.group(1), [found.group(2)]
        else:
            numbers = re.findall(r"\d{5,}", link)
            if not numbers:
                continue
            catalog, versions = numbers[-1], [str(v) for v in range(9, 0, -1)]   # the newest version first
        for version in versions:
            pdf_url = PENNY_PDF.format(catalog=catalog, version=version)
            pdf = download(pdf_url, show_errors=False)
            if pdf is None or pdf[:4] != b"%PDF":
                continue
            flyer_week = penny_pdf_week(pdf)
            if flyer_week is None or flyer_week == (year, week_number):
                print("   found", pdf_url)
                return pdf
            print("   ", pdf_url, "is the flyer of week", str(flyer_week[1]), "- not week", str(week_number))
            break
    if content is not None:
        os.makedirs("logs", exist_ok=True)
        with open("logs/ingest_penny_1.txt", "wb") as file:
            file.write(content)
        print("   -> your market's data is saved in logs/ingest_penny_1.txt (send it to Claude)")
    print("   -> no Penny flyer for this week (maybe not published yet). You can also download it yourself",
          "and put it into data/flyers/penny/")
    return None


# 1. which week? the week of TOMORROW (a run on Sunday gets Monday's new flyers), or the number you typed
today = datetime.date.today()
if len(sys.argv) > 1:
    year, week_number = today.year, int(sys.argv[1])
else:
    year, week_number, weekday = (today + datetime.timedelta(days=1)).isocalendar()
if week_number < 1 or week_number > 53:
    print("There is no week", week_number, "- type a number from 1 to 53, e.g.: python pipeline/ingest.py 47")
    exit(1)
week = str(year) + "-W" + str(week_number).zfill(2)
print("Week:", week)

# 2. every store: skip if already there, else download it into the store's folder
results = {}
for store, addresses in STORES.items():
    print("\n" + store.upper())
    target = storage.flyers_folder(store) + "/" + store + "_" + week + ".pdf"
    if len(sys.argv) == 1 and os.path.exists(target):
        print("   already there - nothing to download")
        results[store] = "already there"
        continue
    name = ""
    if store == "lidl":                                # Lidl: look up this week's flyer name first
        name = find_lidl_name(year, week_number)
        if name is None:
            results[store] = "FAILED"
            continue
    if store == "penny":                               # Penny: the flyer is looked up in your market's data
        pdf = find_penny_flyer(year, week_number)
    else:
        week_addresses = [address.format(week=str(week_number).zfill(2), name=name) for address in addresses]
        if store == "kaufland":                        # Kaufland: the PDF link from the flyer list first, the old addresses after
            link = find_kaufland_link(year, week_number)
            if link:
                week_addresses.insert(0, link)
        pdf = get_pdf(week_addresses, "ingest_" + store)
    if pdf is None:
        results[store] = "FAILED"
        continue
    with open(target, "wb") as file:
        file.write(pdf)
    print("   -> saved:", target, "(" + str(round(len(pdf) / 1_000_000, 1)) + " MB)")
    results[store] = "downloaded"
    storage.delete_old_flyers(store)                   # keep only the newest weeks of this store

# 3. summary: did every store work?
print("\nSUMMARY", week + ":", ", ".join(store + " " + result for store, result in results.items()))
if "FAILED" in results.values():
    exit(1)