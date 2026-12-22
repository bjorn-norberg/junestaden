"""Återskapar startsidans telefonbilder (public/img/*.webp) och delningsbilden (og.jpg).

Körning (från mappen Junestaden):
    python design/skarmdumpar.py nordrange            en bild
    python design/skarmdumpar.py alla                 alla fyra telefonbilder + delningsbilden
    python design/skarmdumpar.py tvatt                tvättstugebokningens fyra skärmar (från demon)
    python design/skarmdumpar.py og                   bara delningsbilden
    python design/skarmdumpar.py epa --skriv          skriv direkt till public/img/ (annars till design/_ut/)

Krav: Python 3.10+, `pip install playwright pillow`, och Microsoft Edge installerat
(Playwright startas med channel="msedge", så ingen separat webbläsare behöver hämtas).

Skriptet går mot de LIVE-sajterna (https://nordrange.se, epa.junestaden.se, bygg.junestaden.se,
vvs.junestaden.se), så internet krävs. Delningsbilden ritas från design/og.html,
som i sin tur läser bilderna i public/img/. Kör därför först telefonbilderna och sedan delningsbilden.

Bildformat (se INSTRUKTIONER.md): telefonbilder 600 x 1298 WebP (kvalitet 82), delningsbild 1200 x 630 JPG (kvalitet 92).
Bara övre ~65 % av varje telefonbild syns på startsidans kort, så det viktiga ska ligga högt upp.
Höj ?v= på og:image i både public/index.html och public/om.html när delningsbilden byts (Om mig använder samma bild).
"""
import asyncio
import os
import sys
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
UT_TEST = ROOT / "design" / "_ut"
IMG = ROOT / "public" / "img"
# Döljer "Installera som app"-rutor så att de inte hamnar på bilderna
HIDE = "[class*=install],[id*=install],.toast,.sheet{display:none!important}"
W, H = 600, 1298  # telefonbildens slutstorlek (förhållande 390 x 844)


async def gå_till(sida, url, försök=8):
    """Går till en adress. Ibland ger namnuppslag ett tillfälligt fel (Portmaster), så prova några gånger."""
    for _ in range(försök):
        try:
            await sida.goto(url, wait_until="networkidle", timeout=30000)
            return
        except Exception:
            await asyncio.sleep(2)
    raise SystemExit("Kunde inte nå " + url)


async def ny_telefon(webbläsare, bredd, höjd):
    ctx = await webbläsare.new_context(
        viewport={"width": bredd, "height": höjd}, device_scale_factor=2, is_mobile=True,
        has_touch=True, locale="sv-SE", color_scheme="dark")
    return ctx, await ctx.new_page()


async def välj_första_förslag(sida, fält, text):
    """Skriver i ett platsfält (Photon) och väljer första träffen i just det fältets lista."""
    await sida.fill("#" + fält, text)
    await sida.wait_for_timeout(1800)
    lista = await sida.get_attribute("#" + fält, "aria-controls")
    val = sida.locator("#" + lista + " li").first
    await val.wait_for(timeout=15000)
    await val.dispatch_event("pointerdown")
    await sida.wait_for_timeout(700)


def spara_telefonbild(png_väg, mål):
    im = Image.open(png_väg).convert("RGB").resize((W, H), Image.LANCZOS)
    im.save(mål, "WEBP", quality=82, method=6)
    print("  sparad", mål, mål.stat().st_size // 1024, "kB")


async def nordrange(p, tmp):
    """Rutten Jönköping -> Trondheim, 80 % batteri: karta med tre numrerade laddstopp och stopplistan under."""
    b = await p.chromium.launch(channel="msedge")
    ctx, sida = await ny_telefon(b, 390, 844)
    await gå_till(sida, "https://nordrange.se/")
    await sida.add_style_tag(content=HIDE)
    await sida.wait_for_timeout(1200)
    await välj_första_förslag(sida, "from", "Jönköping")
    await välj_första_förslag(sida, "to", "Trondheim")
    await sida.keyboard.press("Escape")          # stänger förslagslistan som annars täcker knappen
    await sida.wait_for_timeout(300)
    await sida.locator("#go").dispatch_event("click")
    await sida.wait_for_timeout(14000)           # rutt + väder + laddstopp tar tid
    # Kartans överkant 72 px från toppen (under sidhuvudet)
    await sida.evaluate("""() => { const c=document.querySelector('canvas'); const m=c.closest('[class*=maplibre],[class*=mapbox],[id*=map]')||c.parentElement.parentElement;
        window.scrollTo(0, window.scrollY + m.getBoundingClientRect().top - 72); }""")
    await sida.wait_for_timeout(800)
    # Dra kartan 28 px uppåt så att startpunkten (Jönköping) syns ovanför kartans källhänvisning
    box = await sida.evaluate("(() => { const r=document.querySelector('canvas').getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; })()")
    x, y = box[0] + box[2] * 0.3, box[1] + box[3] * 0.55
    await sida.mouse.move(x, y); await sida.mouse.down(); await sida.mouse.move(x, y - 28, steps=12); await sida.mouse.up()
    await sida.wait_for_timeout(2000)
    await sida.screenshot(path=str(tmp / "nordrange.png"))
    await b.close()


async def epa(p, tmp):
    """Jönköping -> Gränna. Bredare fönster (468 x 1013) så att kartan och kostnadskortet får plats."""
    b = await p.chromium.launch(channel="msedge")
    ctx, sida = await ny_telefon(b, 468, 1013)
    await gå_till(sida, "https://epa.junestaden.se/?shot=1")
    await sida.add_style_tag(content=HIDE)
    await sida.wait_for_timeout(1500)
    await välj_första_förslag(sida, "from", "Jönköping")
    await välj_första_förslag(sida, "to", "Gränna")
    await sida.keyboard.press("Escape")
    await sida.wait_for_timeout(8000)
    # Avresa 09:00 så att "Framme" blir en dagtid och inte "imorgon" när bilden tas sent på kvällen
    await sida.fill("#depart", "09:00")
    await sida.evaluate("document.activeElement && document.activeElement.blur()")   # släpp fokus så att fältet inte ser redigerat ut
    await sida.wait_for_timeout(600)
    # Kortet "Ditt fordon" överst, sedan kartan, vägvalen och kostnadskortet. Hittas inte rubriken används ett fast läge.
    await sida.evaluate("""() => {
        const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
        let n, y = 445;
        while ((n = w.nextNode())) {
            if (n.textContent.trim() === 'Ditt fordon') { y = window.scrollY + n.parentElement.getBoundingClientRect().top - 16; break; }
        }
        window.scrollTo(0, y);
    }""")
    await sida.wait_for_timeout(900)
    await sida.screenshot(path=str(tmp / "epa.png"))
    await b.close()


async def mangd(p, tmp):
    """25 m2 weberfloor 110 fine, 10 mm. Bredare fönster (520 x 1126) så att den gula resultatrutan syns."""
    b = await p.chromium.launch(channel="msedge")
    ctx, sida = await ny_telefon(b, 520, 1126)
    await gå_till(sida, "https://bygg.junestaden.se/?shot=1")
    await sida.add_style_tag(content=HIDE)
    await sida.wait_for_timeout(2000)
    märken = await sida.evaluate("[...document.querySelector('#brandSelect').options].map(o=>o.text)")
    await sida.select_option("#brandSelect", label=[m for m in märken if "weber" in m.lower()][0])
    await sida.wait_for_timeout(500)
    await sida.select_option("#usageSelect", index=0)
    await sida.wait_for_timeout(400)
    await sida.fill("#area", "25")
    await sida.fill("#thickness", "10")
    await sida.wait_for_timeout(1500)
    await sida.evaluate("(off) => { const r=document.querySelector('#area').getBoundingClientRect(); window.scrollTo(0, window.scrollY + r.top - off); }", 95)
    await sida.wait_for_timeout(1500)
    await sida.screenshot(path=str(tmp / "mangdkollen.png"))
    await b.close()


async def vvs(p, tmp):
    """Formelkollens startsida i mobilen, överst."""
    b = await p.chromium.launch(channel="msedge")
    ctx, sida = await ny_telefon(b, 390, 844)
    await gå_till(sida, "https://vvs.junestaden.se/?shot=1")
    await sida.add_style_tag(content=HIDE)
    await sida.wait_for_timeout(2500)
    await sida.screenshot(path=str(tmp / "vvs.png"))
    await b.close()


async def racer(p, tmp):
    """Micro Racer '85: första banan, bilen i fart strax efter start (gasen hålls inne en stund)."""
    b = await p.chromium.launch(channel="msedge")
    ctx, sida = await ny_telefon(b, 390, 844)
    await gå_till(sida, "https://racer.junestaden.se/")
    await sida.wait_for_timeout(1500)
    await sida.get_by_text("Start Engine").click()
    await sida.wait_for_timeout(4800)            # nedräkningen med startljusen
    await sida.keyboard.down("ArrowUp")
    await sida.wait_for_timeout(GAS_MS)
    await sida.screenshot(path=str(tmp / "racer.png"))
    await sida.keyboard.up("ArrowUp")
    await b.close()


async def tvatt(p, tmp):
    """Tvättstugebokningens fyra skärmar från den öppna demon (påhittade uppgifter). Ändrar inget i demon.

    Demoraden och meddelanderutan döljs bara i den egna webbläsaren. Bilderna får inte visa namn på boende,
    så bokningslistan filtreras på Uppegårdsvägen, där de första bokningarna saknar konto. Granska ändå bilderna."""
    b = await p.chromium.launch(channel="msedge")

    async def logga_in(roll):
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3, is_mobile=True,
                                  has_touch=True, locale="sv-SE", timezone_id="Europe/Stockholm")
        sida = await ctx.new_page()
        await gå_till(sida, "https://bokning-demo.rogberga-hsb.workers.dev/")
        await sida.get_by_role("button", name=roll).first.click()
        await sida.locator("nav a", has_text="Boka").last.wait_for(timeout=20000)
        await sida.wait_for_timeout(2500)
        return sida

    async def foto(sida, namn):
        await sida.evaluate("""() => {
            document.querySelectorAll('[role=note]').forEach(e => { if (e.innerText.includes('Demo')) e.style.display = 'none'; });
            document.querySelectorAll('[role=alert]').forEach(e => { if (e.innerText.includes('avbokats')) e.style.display = 'none'; });
            document.activeElement && document.activeElement.blur(); window.scrollTo(0, 0); }""")
        await sida.wait_for_timeout(500)
        await sida.screenshot(path=str(tmp / namn))

    boende = await logga_in("Boende")
    # Boka: första dagen från och med i övermorgon med två lediga pass (visar både ledigt och upptaget)
    await boende.locator("button[aria-label*='2 lediga pass']:not([aria-label*='du har'])").nth(1).click()
    await boende.wait_for_timeout(1500)
    await foto(boende, "tvatt-boka.png")
    # Bokat: dagen med den egna bokningen
    await boende.locator("button[aria-label*='du har en bokning']").first.click()
    await boende.wait_for_timeout(1500)
    await foto(boende, "tvatt-bokad.png")

    styrelse = await logga_in("Styrelsen")
    await styrelse.locator("nav a", has_text="Bokningar").last.click()
    await styrelse.get_by_label("Tvättstuga", exact=True).select_option(label="Uppegårdsvägen")
    await styrelse.wait_for_timeout(2000)
    await foto(styrelse, "tvatt-bokningar.png")
    # Spärr: formuläret fylls i men skickas inte
    await styrelse.locator("nav a", has_text="Admin").last.click()
    await styrelse.get_by_text("Spärrar och service").click()
    await styrelse.get_by_label("Tvättstuga", exact=True).select_option(index=1)
    await styrelse.get_by_label("Anledning").fill("Service av torktumlare")
    await styrelse.wait_for_timeout(800)
    await foto(styrelse, "tvatt-sparr.png")
    await b.close()


TVATT = ("tvatt-boka", "tvatt-bokad", "tvatt-sparr", "tvatt-bokningar")


GAS_MS = 700  # hur länge gasen hålls inne innan bilden tas


async def delningsbild(p, mall, mål):
    """Ritar en mall (design/og*.html) i dubbel upplösning och skalar ned till 1200 x 630."""
    b = await p.chromium.launch(channel="msedge")
    sida = await b.new_page(viewport={"width": 1200, "height": 630}, device_scale_factor=2)
    for _ in range(6):      # typsnitten (Google Fonts) laddas ibland inte, prova då igen
        await sida.goto((ROOT / "design" / mall).as_uri(), wait_until="networkidle")
        await sida.wait_for_timeout(1200)
        if await sida.evaluate("[...document.fonts].some(f => f.family.includes('Instrument Serif') && f.status === 'loaded') && [...document.fonts].some(f => f.family.includes('Inter') && f.status === 'loaded')"):
            break
        await asyncio.sleep(3)
    else:
        raise SystemExit("Typsnitten från Google Fonts gick inte att ladda, så delningsbilden ritades inte.")
    tmp = os.environ.get("TEMP", ".") + "/ogtmp.png"
    await sida.screenshot(path=tmp)
    await b.close()
    Image.open(tmp).convert("RGB").resize((1200, 630), Image.LANCZOS).save(mål, quality=92, optimize=True, subsampling=0)
    print("  sparad", mål, mål.stat().st_size // 1024, "kB")


TELEFON = {"nordrange": (nordrange, "nordrange.png", "nordrange.webp"),
           "epa": (epa, "epa.png", "epa.webp"),
           "mangd": (mangd, "mangdkollen.png", "mangdkollen.webp"),
           "vvs": (vvs, "vvs.png", "vvs.webp"),
           "racer": (racer, "racer.png", "racer.webp")}
DELNING = {"og": ("og.html", "og.jpg"), "og-tvatt": ("og-tvatt.html", "og-tvatt.jpg")}


async def main(argv):
    skriv = "--skriv" in argv
    mål = [a for a in argv if not a.startswith("--")] or ["alla"]
    if "alla" in mål:
        mål = list(TELEFON) + ["tvatt"] + list(DELNING)
    ut = IMG if skriv else UT_TEST
    ut.mkdir(parents=True, exist_ok=True)
    tmp = Path(os.environ.get("TEMP", ".")) / "skarmdumpar"
    tmp.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        for m in mål:
            print(m)
            if m in TELEFON:
                fn, png, webp = TELEFON[m]
                await fn(p, tmp)
                spara_telefonbild(tmp / png, ut / webp)
            elif m == "tvatt":
                await tvatt(p, tmp)
                for namn in TVATT:
                    spara_telefonbild(tmp / (namn + ".png"), ut / (namn + ".webp"))
            elif m in DELNING:
                mall, fil = DELNING[m]
                await delningsbild(p, mall, ut / fil)
            else:
                raise SystemExit("Okänt mål: " + m + ". Välj bland: " + ", ".join(list(TELEFON) + ["tvatt"] + list(DELNING)) + ", alla")
    if not skriv:
        print("Klart. Bilderna ligger i", ut, "(lägg dem i public/img/ för att använda dem, eller kör med --skriv).")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
