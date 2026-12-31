# ingest.py (stage 1 of 8) - downloads this week's flyers, every store into its own folder
#
# How it works:
#   Kaufland, Netto, Lidl and Penny -> data/flyers/<store>/<store>_2026-W47.pdf
#   + the other flyers of Kaufland and Lidl that belong to the same week (specials), in the same folder:
#     <store>_2026-W53_2.pdf, _3.pdf ... (run.py reads them like the weekly flyer and adds their offers to the week)
#     Every run looks for NEW extra flyers, also when the weekly flyer is already there. Each one is downloaded once:
#     data/flyers/extra_flyers.csv keeps its link (to download one again: delete its PDF)
#   Penny: put your Penny market's number into PENNY_MARKET below. To find it: open penny.de, choose your market,
#          press F12 -> "Network", type market_ in the filter, reload the page -> the number after "market_"
#   python pipeline/ingest.py       the week of tomorrow (on Sunday = next week): a weekly flyer that is missing is
#                                   downloaded, one that is already there is kept; new extra flyers are downloaded
#   python pipeline/ingest.py 46    week 46, the weekly flyers always downloaded again (+ new extra flyers)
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
#   - week 53: Lidl had 2 flyers starting that week, and the first one in the list was taken: the 12-page New Year
#     fireworks flyer (29.12.-01.01., 56 offers) instead of the weekly flyer (28.12.-02.01.)
#     -> lidl_name_in() takes the flyer that starts first, then the one that runs longest
#   - week 53: Kaufland had a 2nd flyer too ("Kaufland" 29.12.-31.12.), and specials are not weekly: Lidl's
#     "Sonderprospekte" run for months, Kaufland's "Dauerhaft im Preis gesenkt" 01.10.-28.02. -> every flyer with
#     offers in the list belongs to ONE week: the week of its first shopping day (a Sunday start counts as Monday),
#     so a 3-day, a weekly and a 5-month flyer are each read once. Not offers: Lidl-Reisen (travel), Lidl Connect
#     (phone tariffs), Kaufland "Magazine" (company reports). Netto's other flyers are catalogues of its online
#     shop (order online, not in the store) and Penny has one flyer a week -> only Kaufland and Lidl have extras
#   - the download ran as soon as the file was read, so the tests could not use its functions -> main()
#   - the extra flyers were only looked for when the weekly flyer was downloaded, so a run with the weekly flyers
#     already there found none -> the lists are read on every run; a flyer already in extra_flyers.csv is skipped
#   - week 53 on my PC: the weekly Lidl flyer there was the fireworks flyer (taken before the fix), and the run only
#     said "CHECK" -> an extra flyer that is the same file as your weekly flyer means that file is the wrong one:
#     the weekly flyer is downloaded, the old file is saved as the extra flyer it is, run.py makes that store again
#   - the extra flyers had folders of their own (data/flyers/extra/<store>) -> they are in the store's folder now

import os
import re
import sys
import datetime
import json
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
    (the last day, because Kaufland's flyer can start on the Sunday before the week)
    -> (the PDF link or None, the list it read or None)"""
    print("   looking for the flyer in", KAUFLAND_LIST)
    content = download(KAUFLAND_LIST)
    if content is None:
        return None, None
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
        return None, content
    link = sorted(found)[0][1]
    print("   -> found:", link)
    return link, content


def lidl_name_in(text, year, week_number):
    """the weekly Lidl flyer of one week in a list of flyers -> its name (None if it is not in the list)
    Several flyers can start in the same week: in week 53 the New Year fireworks flyer
    'aktionsprospekt-29-12-2026-01-01-2027-6d4b45' (from Tuesday) came first in the list and was taken,
    the weekly flyer is 'aktionsprospekt-28-12-2026-02-01-2027-e2c951' (Monday to Saturday)
    -> the flyer that starts first, then the one that runs longest (then the name with its code)"""
    found_names = []
    for found in re.finditer(r"aktionsprospekt-(\d\d)-(\d\d)-(\d{4})-(\d\d)-(\d\d)-(\d{4})(-[0-9a-z]+)?", text):
        try:
            first_day = datetime.date(int(found.group(3)), int(found.group(2)), int(found.group(1)))
            last_day = datetime.date(int(found.group(6)), int(found.group(5)), int(found.group(4)))
        except ValueError:                                # not a real date -> ignore it
            continue
        first_year, first_week, first_weekday = first_day.isocalendar()
        if first_year == year and first_week == week_number:
            found_names.append((first_day, -(last_day - first_day).days, -len(found.group(0)), found.group(0)))
    if not found_names:
        return None
    return min(found_names)[3]


def find_lidl_name(year, week_number):
    """look up this week's Lidl flyer name in Lidl's flyer lists
    'aktionsprospekt-09-11-2026-14-11-2026-de787e' -> its first day (09.11.2026) must be in the week we want
    -> (the name, the list it was found in)  ((None, None): then the lists are saved in logs/ so Claude can look at them)"""
    answers = []
    for url in LIDL_LISTS:
        print("   looking for the flyer name in", url)
        content = download(url)
        if content is None:
            continue
        answers.append(content)
        name = lidl_name_in(content.decode("utf-8", errors="ignore"), year, week_number)
        if name:
            print("   -> found:", name)
            return name, content
    os.makedirs("logs", exist_ok=True)
    for number in range(len(answers)):
        with open("logs/ingest_lidl_list_" + str(number + 1) + ".txt", "wb") as file:
            file.write(answers[number])
    print("   -> no Lidl flyer for this week in the lists (maybe not published yet)")
    if answers:
        print("   -> the lists are saved in logs/ingest_lidl_list_*.txt (send them to Claude)")
    return None, None


# ---------- extra flyers: the other flyers of a store that belong to the same week ----------
# Kaufland's and Lidl's flyer lists have every flyer with its first and last day and its PDF link.
EXTRA_FLYER_STORES = ["kaufland", "lidl"]      # Netto: only online-shop catalogues; Penny: one flyer a week


def shopping_week(day):
    """the week a flyer belongs to = the week of its first shopping day (the shops are closed on Sunday)
    2026-12-27 (a Sunday) -> (2026, 53) ;  2026-12-29 -> (2026, 53) ;  2026-10-01 -> (2026, 40)"""
    if day.weekday() == 6:                             # Sunday -> Monday
        day = day + datetime.timedelta(days=1)
    year, week_number, weekday = day.isocalendar()
    return year, week_number


def is_offer_flyer(store, category, subcategory):
    """True for flyers with the store's offers. Lidl: 'Filial-Angebote' (not 'Lidl-Reisen' = travel, not
    'Lidl Connect' = phone tariffs). Kaufland: every list except 'Magazine...' (company reports)"""
    if store == "lidl":
        return category == "Filial-Angebote"
    if store == "kaufland":
        return not subcategory.startswith("Magazine")
    return False


def offer_flyers(content, store):
    """Kaufland's or Lidl's flyer list (the same flyer system) -> its flyers with offers, e.g.
    {'title': 'Guten Rutsch ins neue Jahr 2027', 'start': 2026-12-29, 'end': 2027-01-01, 'pdf': 'https://...pdf',
     'id': '01a28496-...', 'page': 'https://www.lidl.de/l/prospekte/aktionsprospekt-29-12-2026-01-01-2027-6d4b45/...'}"""
    try:
        data = json.loads(content)
    except ValueError:                                 # not a list (e.g. Lidl's web page) -> no flyers
        return []
    flyers = []
    for category in data.get("categories") or []:
        for subcategory in category.get("subcategories") or []:
            if not is_offer_flyer(store, category.get("name") or "", subcategory.get("name") or ""):
                continue
            for flyer in subcategory.get("flyers") or []:
                try:
                    start = datetime.date.fromisoformat(flyer["offerStartDate"])
                    end = datetime.date.fromisoformat(flyer["offerEndDate"])
                except (KeyError, TypeError, ValueError):    # no dates -> not a flyer of a week
                    continue
                if not flyer.get("pdfUrl"):
                    continue
                flyers.append({"title": ((flyer.get("name") or "") + " " + (flyer.get("title") or "")).strip(),
                               "start": start, "end": end, "pdf": flyer["pdfUrl"], "id": flyer.get("id") or "",
                               "page": flyer.get("flyerUrlAbsolute") or ""})
    return flyers


def extra_flyers_in(content, store, year, week_number, weekly):
    """the OTHER flyers with offers of this week (see shopping_week); the weekly flyer is left out
    (weekly = its name 'aktionsprospekt-28-12-2026-02-01-2027-e2c951' or its PDF link) -> the earliest start first.
    A flyer counts once, in the week it starts, however long it runs (3 days, a week or 5 months)"""
    found = []
    for flyer in offer_flyers(content, store):
        if shopping_week(flyer["start"]) != (year, week_number):
            continue
        if weekly and ((flyer["id"] and flyer["id"] in weekly) or flyer["pdf"] == weekly or "/" + weekly + "/" in flyer["page"]):
            continue                                   # the weekly flyer itself
        if flyer["pdf"] not in [other["pdf"] for other in found]:
            found.append(flyer)
    return sorted(found, key=lambda flyer: (flyer["start"], flyer["end"], flyer["pdf"]))


def same_file(pdf, path):
    """True if the downloaded PDF is exactly the file at path (first the size, then every byte)"""
    if not os.path.exists(path) or os.path.getsize(path) != len(pdf):
        return False
    with open(path, "rb") as file:
        return file.read() == pdf


def download_new_extra_flyers(store, week, year, week_number, flyer_list, weekly):
    """the store's other flyers of this week that are NOT downloaded yet -> data/flyers/<store>/<store>_<week>_2.pdf,
    _3.pdf ... and a line in data/flyers/extra_flyers.csv (in_week_file = no: run.py adds its offers)
    -> (how many new flyers, True if one of them is the same file as the weekly flyer you have)
    A flyer already in the list is skipped (if its PDF was deleted, it is downloaded again under the same name).
    A flyer that fails is skipped: the weekly flyer is already saved."""
    known = storage.read_extra_list()
    weekly_path = storage.flyer_path(store, week)
    saved, same_as_weekly = 0, False
    for flyer in extra_flyers_in(flyer_list, store, year, week_number, weekly):
        line = None
        for old in known:
            if storage.extra_store_week(old["file"]) == (store, week) and old["pdf_link"] == flyer["pdf"]:
                line = old
        if line and os.path.exists(storage.flyers_folder(store) + "/" + line["file"]):
            continue                                   # downloaded before
        print("   extra flyer:", flyer["title"], "(" + flyer["start"].strftime("%d.%m.") + " - "
              + flyer["end"].strftime("%d.%m.%Y") + ")")
        pdf = download(flyer["pdf"])
        if pdf is None or pdf[:4] != b"%PDF":
            print("   -> not downloaded - skipped")
            continue
        if same_file(pdf, weekly_path):
            print("   -> the same file as your weekly flyer", weekly_path, "- not saved (its offers are already in)")
            same_as_weekly = True
            continue
        if line is None:                               # first the line in the list, then the file
            path = storage.extra_flyer_path(store, week, storage.next_extra_number(store, week))
            line = {"file": os.path.basename(path), "title": flyer["title"],
                    "first_day": flyer["start"].isoformat(), "last_day": flyer["end"].isoformat(),
                    "in_week_file": "no", "pdf_link": flyer["pdf"]}
            known.append(line)
            storage.save_extra_list(known)
        path = storage.flyers_folder(store) + "/" + line["file"]
        with open(path, "wb") as file:
            file.write(pdf)
        saved = saved + 1
        print("   -> saved:", path, "(" + str(round(len(pdf) / 1_000_000, 1)) + " MB)")
    return saved, same_as_weekly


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
        text = pdf[0].get_text().replace("\u2009", " ") if pdf.page_count > 0 else ""
        pdf.close()
    except Exception:
        return None
    match = re.search(r"KW\s*\d{1,2}\s+vom\s+\d{1,2}\.\d{1,2}\.(?:\d{2,4})?\s*[–-]\s*(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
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


def weekly_pdf(store, addresses, year, week_number, name, link):
    """download the weekly flyer of one store -> the PDF (or None)
    name = Lidl's flyer name, link = Kaufland's PDF link from its list (tried first, the old addresses after)"""
    if store == "penny":                               # Penny: the flyer is looked up in your market's data
        return find_penny_flyer(year, week_number)
    week_addresses = [address.format(week=str(week_number).zfill(2), name=name) for address in addresses]
    if link:
        week_addresses.insert(0, link)
    return get_pdf(week_addresses, "ingest_" + store)


def save_pdf(path, pdf):
    """write a downloaded PDF to its file and show its size"""
    with open(path, "wb") as file:
        file.write(pdf)
    print("   -> saved:", path, "(" + str(round(len(pdf) / 1_000_000, 1)) + " MB)")


def main():
    """download the flyers of one week (see the top of this file)"""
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
    storage.move_old_extra_folder()                        # once: data/flyers/extra/<store> -> the store folders

    # 2. every store: the weekly flyer (kept if it is already there, else downloaded), then the NEW extra flyers
    results = {}
    for store, addresses in STORES.items():
        print("\n" + store.upper())
        target = storage.flyers_folder(store) + "/" + store + "_" + week + ".pdf"
        already_there = len(sys.argv) == 1 and os.path.exists(target)
        if already_there:
            print("   weekly flyer already there - not downloaded again")
            results[store] = "already there"
        name, link = "", None
        flyer_list, weekly = None, ""                      # the flyer list and the weekly flyer in it (for the extras)
        if store == "lidl":                                # Lidl: look up this week's flyer name first
            name, flyer_list = find_lidl_name(year, week_number)
            weekly = name or ""
            if name is None and not already_there:
                results[store] = "FAILED"
                continue
        if store == "kaufland":                            # Kaufland: the list, to know the weekly flyer and the others
            link, flyer_list = find_kaufland_link(year, week_number)
            weekly = link or ""
        if not already_there:
            pdf = weekly_pdf(store, addresses, year, week_number, name, link)
            if pdf is None:
                results[store] = "FAILED"
                continue
            save_pdf(target, pdf)
            results[store] = "downloaded"
        if store in EXTRA_FLYER_STORES:                    # Kaufland and Lidl: the other flyers of this week
            if flyer_list is None or not weekly:
                print("   -> could not look for extra flyers this time (the flyer list did not answer)")
            else:
                new, same_as_weekly = download_new_extra_flyers(store, week, year, week_number, flyer_list, weekly)
                if same_as_weekly:                         # the weekly flyer you have is one of the OTHER flyers
                    print("   -> so", target, "is not this week's weekly flyer - downloading the weekly flyer")
                    pdf = weekly_pdf(store, addresses, year, week_number, name, link)
                    if pdf is None:
                        results[store] = results[store] + " (CHECK: your weekly flyer is another flyer of this week)"
                    else:
                        save_pdf(target, pdf)              # run.py makes the week again with it
                        results[store] = "weekly flyer downloaded again (the one you had was another flyer of this week)"
                        more, same_as_weekly = download_new_extra_flyers(store, week, year, week_number, flyer_list,
                                                                         weekly)
                        new = new + more                   # the flyer you had is now saved as an extra flyer
                if new:
                    results[store] = results[store] + " (+ " + str(new) + " new extra flyer(s))" if False else results[store] + " + " + str(new) + " new extra flyer(s)"
        storage.delete_old_flyers(store)                   # keep only the newest weeks of this store

    # 3. summary: did every store work?
    print("\nSUMMARY", week + ":", ", ".join(store + " " + result for store, result in results.items()))
    if "FAILED" in results.values():
        exit(1)


if __name__ == "__main__":
    main()