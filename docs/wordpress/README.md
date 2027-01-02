# WordPress (bohemiadefense.com)

## 2. 1. 2027 (poledne): OreOrbit je jen atlas zdarma

Jeden vypínač pro atlas, knihovnu i e-maily: `paidOffers: "off"` v `atlas/config.js`. `"on"` vrátí Monitoring i posouzení (k tomu z historie gitu i úvodní stránky a odkazy v `atlas/index.html`). Běžící účty Monitoringu se nemění.

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Místo „Spustit Monitoring“ je atlas zdarma, místo hovoru odkaz na madali.cz.
2. `/legal/` a `/pravni-informace/`: celé `legal-en.html` a `legal-cs.html`. Nová první věta u Monitoringu: nepřijímá nové objednávky.
3. Regenerovat soubory a data, Purge All Caches.

## 2. 1. 2027: David Madali je AI humanista, domov osobní značky je madali.cz

1. Code Snippets id 8: celý blok z `jsonld-sitewide.html` (osoba: AI humanist, témata AI; bez nabídky služeb).
2. Code Snippets, nový PHP snippet „oo personal pages“: celý `personal-pages.php`, spouštět na webu (front end). `/david-madali/` a `/david-madali-cz/` vedou trvale na `madali.cz/about` a `madali.cz/o-mne`. Zpět: snippet vypnout. `founder-*.txt` zůstávají jako záloha.
3. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Karta zakladatele, otázka „Kdo je David Madali?“ a patička vedou na madali.cz.
4. Rank Math, titulek a popis úvodních stránek:
   - 5581: „Bohemia Defense | Founded by David Madali, AI humanist“ · „Analysis of Europe's defence industry and the OreOrbit atlas. A project by David Madali, an AI humanist from Prague who brings AI into companies.“
   - 6312: „Bohemia Defense | Projekt Davida Madaliho, AI humanisty“ · „Rozbory evropského obranného průmyslu a atlas OreOrbit. Projekt Davida Madaliho, AI humanisty z Prahy, který zavádí AI do firem.“
5. VEDOS: `llms.txt` do kořene webu.
6. Regenerovat soubory a data, Purge All Caches.

Čeština je na madali.cz v kořeni, angličtina na `/en`. Stará adresa `madali.cz/cs/` jen přesměrovává.

## 28. 12. 2026: články podle režimu zařízení, bloky na konci článku

Vloženo a ověřeno na všech 16 článcích (telefon i počítač, světlý i tmavý režim).

1. Code Snippets id 17 „article blocks“: celý `article-blocks.php` (bez řádku `<?php`), rozsah front-end. Na zařízení ve světlém režimu jsou články (jen příspěvky) světlé, jinak tmavé. Snippet také vykresluje blok atlasu, „Související článek“, sbalené zdroje a opravuje formulář komentářů (bílá plocha, zarovnání na telefonu).
2. Barvy v obsahu článků se nepíšou napevno: `var(--bd-paper)`, `var(--bd-dim)`, `var(--bd-line)`, jinak ve světlém režimu zmizí.
3. Úvodní stránky, atlas a výpisy článků zůstávají tmavé.

## 28. 12. 2026: články o Moa a Kubě

Vydány příspěvky 6893 (`/cuba-moa-nickel-us-strikes/`) a 6894 (`/kuba-moa-nikl-americke-udery/`).

1. Code Snippets id 9 „czech language tags“: do seznamu `is_single( array( … ) )` přidáno 6894, aby český článek měl `cs-CZ` (vloženo a ověřeno).
2. `llms.txt` v kořeni webu (panel VEDOS → Správce souborů): nový řádek v části Analysis.
3. Stránky niklu v atlasu na články odkazují (`updater/oreorbit_pages.py`), staví je robot.

## 28. 12. 2026: BBC z úvodu k zakladateli

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Řádek o BBC už není na první obrazovce, je v kartě „Zakladatel David Madali“ (David: do úvodu nepatří).
2. Regenerovat soubory a data, Purge All Caches.

## 28. 12. 2026: BBC na první obrazovku, reakce odkazů po najetí

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Řádek o BBC se přesunul z reference pod úvodní titulek; odkazy na analýzy a „Spustit Monitoring“ reagují na najetí myší.
2. Regenerovat soubory a data, Purge All Caches.

## 27. 12. 2026: přechod k zakladateli bez prázdné obrazovky

1. Elementor 5581 a 6312: celé `home-en.html` a `home-cs.html` (až po nasazení `atlas/home/`; V = 4).
2. Purge All Caches.

V `scena.js` zhasnou analýzy dřív a nadpis o zakladateli se ukáže ještě ve tmě, teprve pak se rozsvítí portrét. Portrét se nesmí prolnout s fotkou dolu (David).

## 27. 12. 2026: náhledový obrázek úvodních stránek (vloženo)

1. Rank Math → Social → Facebook image: stránka 5581 (EN) má `og-bd-en-v1.jpg` (médium 6860), stránka 6312 (CS) `og-bd-cs-v1.jpg` (médium 6861). Místo obrázku atlasu je na náhledu fotka z úvodní stránky (U.S. Army, volné dílo) a věta značky. Atlas si obrázek nechal.

## 27. 12. 2026: rychlost, titulky, strukturovaná data

1. Elementor 5581 a 6312: celé `home-en.html` a `home-cs.html` (až po nasazení `atlas/home/`; obrázky jsou nově WebP, V = 2).
2. Rank Math, SEO titulek: 5581 „Bohemia Defense · Defence industry and critical minerals, Prague“, 6312 „Bohemia Defense · Obranný průmysl a kritické suroviny, Praha“.
3. Purge All Caches.

## 27. 12. 2026: logo na českých stránkách vede na /cs/

Code Snippets id 9 „czech language tags“, na konec (vloženo a ověřeno):

```php
// the header logo on Czech pages leads to the Czech home
add_filter( 'get_custom_logo', function ( $html ) {
	if ( bd_is_cs() ) {
		$html = str_replace( 'href="' . esc_url( home_url( '/' ) ) . '"', 'href="' . esc_url( home_url( '/cs/' ) ) . '"', $html );
	}
	return $html;
}, 20 );
```

## 27. 12. 2026: kulaté menu vypnuté

1. Code Snippets id 5 „Hamburger menu everywhere“: vypnout (David). Podstránky vedou na úvod logem.
2. Elementor 5581 a 6312: celé `home-en.html` a `home-cs.html`, v hlavičce zůstaly jen Analýzy a jazyk. Purge All Caches.

## 27. 12. 2026: kratší menu

1. Code Snippets id 5 „Hamburger menu everywhere“: celý `site-menu.html`. Pět položek a tři drobné odkazy, bez zelené tečky a popisků.
2. Purge All Caches.

## 27. 12. 2026: nová úvodní stránka (scrollovací příběh)

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Nová stránka: wolfram od výstřelu k dolu, tři nejnovější analýzy, zakladatel, reference, BBC, Monitoring, kontakt, otázky a odpovědi.
2. Skripty a obrázky jsou v `atlas/home/` a nasazují se s atlasem. Po jejich změně zvyšte `V` v `build_home.py`, spusťte ho a vložte obě stránky znovu.
3. Text a styl upravujte v `home.tpl.html`, ne v `home-*.html`.
4. Regenerovat soubory a data, Purge All Caches.

## 27. 12. 2026 (odpoledne): nový osobní claim

1. `/david-madali/` a `/david-madali-cz/`: řádek `dm-claim` podle `founder-en.txt` a `founder-cs.txt`.
2. Rank Math u obou stránek: obrázek pro sdílení `og-david-madali-pole-2026-12.jpg` a `og-david-madali-pole-cs-2026-12.jpg`. Nakonec Purge All Caches.

## 27. 12. 2026: stránky zakladatele a osobní claim

1. `/david-madali/`: celý `founder-en.txt`; `/david-madali-cz/`: celý `founder-cs.txt`. Pod jménem je osobní claim místo věty OreOrbitu, klastr „helped set up“ / „podílel jsem se na vzniku“.
2. Code Snippets id 8: celý blok z `jsonld-sitewide.html` (bez odkazu na nepoužívaný profil X).
3. Code Snippets, nový PHP snippet „oo one David Madali“: celý `one-person.php`. Rank Math jinak vypisuje druhou osobu s adresou `/author/david-madali/`.
4. Rank Math u obou stránek: titulek, popis a obrázek pro sdílení s portrétem; v nastavení sociálních sítí prázdné pole Twitter.
5. VEDOS: `llms.txt`. Nakonec Purge All Caches.

## 25. 12. 2026: reference pod zakladatelem

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Pod medailonkem zakladatele přibyl řádek s referencí od Spectral Spaces (souhlas z 29. 11. 2026; logo ani fotka se bez dalšího souhlasu nepřidávají).
2. Regenerovat soubory a data, Purge All Caches.

## 25. 12. 2026: nová obálka knihy

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Obrázek obálky dostal `?v=2412i`, jinak CDN ukazuje starou obálku ještě 30 dní.
2. Regenerovat soubory a data, Purge All Caches.

## 25. 12. 2026: čeština

1. `/david-madali-cz/`: celý `founder-cs.txt`; `/pravni-informace/`: celý `legal-cs.html`. Jen opravy formulací.

## 25. 12. 2026: ukázka pondělního e-mailu vedle textu

1. Elementor 5581: celý `home-en.html`; 6312: celý `home-cs.html`. Nový obrázek ukázky (světlý e-mail) stojí vedle textu a odkazů, vpravo už není prázdno.
2. Regenerovat soubory a data, Purge All Caches.

## 25. 12. 2026: vlastní stránka 404

1. Code Snippets → nový snippet typu PHP, název „oo 404 page“, spouštět na webu (front end): vložit celý obsah `not-found-page.php`. Stránka 404 šablony měla skoro bílý nadpis na bílé kartě a uříznuté tlačítko hledání.
2. Performance → Purge All Caches.
3. Ověřit `https://bohemiadefense.com/neexistuje/` i `/atlas/neexistuje.html`: stav 404 a tmavá stránka v obou jazycích.

## 24. 12. 2026: karta Monitoringu na domovských stránkách

1. `home-en.html` → Elementor stránka 5581 (https://bohemiadefense.com/wp-admin/post.php?post=5581&action=elementor), widget HTML: klikněte do kódu, Ctrl+A, vložte celý soubor. Mění se jen věta v kartě Monitoring (upozornění v den změny a osobní pondělní vydání).
2. `home-cs.html` → Elementor stránka 6312 (https://bohemiadefense.com/wp-admin/post.php?post=6312&action=elementor), stejně.
3. Aktualizovat, Elementor → Nástroje → Regenerovat soubory a data, W3 Total Cache → Purge All Caches.

## 23. 12. 2026: počítání příchodů z LinkedInu a Instagramu

1. Code Snippets → nový PHP snippet „count arrivals“ (jen front end): celý obsah souboru `count-arrivals.php`, aktivovat. Počítá anonymní denní součty `from:linkedin-web` a `from:instagram-web`.
2. W3 Total Cache → Performance → Purge All Caches.

## 22. 12. 2026: kniha v Apple Books

1. `jsonld-sitewide.html`: u knihy odkaz na Apple Books (EN i CS), u organizace firemní stránka na LinkedInu místo osobního profilu. Vložit do Code Snippets, pak Purge All Caches.
2. `llms.txt` v kořeni webu: odkazy na Apple Books.

## 14. 12. 2026: nové logo

1. `home-en.html` (stránka 5581) a `home-cs.html` (6312): nový snímek atlasu `oreorbit-2026-12-14.jpg` s novým znakem. Vložit celé soubory.
2. Ikona webu (Vzhled, Identita webu): nový čtverec s dvanácti čtverci.
3. Logo v JSON-LD má stejnou adresu, soubor se vyměnil s nasazením atlasu.

## 11. 12. 2026: klidnější úvodní stránky (bez pulzování, záře a rámečků)

Pravidlo z designu: žádné pulzující tečky, záře ani karty. Na úvodních stránkách zůstalo pulzující kolečko na mapě, pulzující tečka v pruhu „live“, záře u zapnuté tlačítkové tečky a řádky s kulatými rohy a barevným přechodem po najetí myší. Vše je pryč, nic jiného se nemění.

1. `home-en.html` celý do HTML widgetu na https://bohemiadefense.com/wp-admin/post.php?post=5581&action=elementor (Ctrl+A v poli s kódem, vložit).
2. `home-cs.html` celý do HTML widgetu na https://bohemiadefense.com/wp-admin/post.php?post=6312&action=elementor.
3. Aktualizovat, Elementor → Nástroje → Regenerovat soubory a data, W3 Total Cache → Purge All Caches. Potom napiš „zkontroluj WordPress“.

## 10. 12. 2026: claim na profilových stránkách

1. `founder-en.txt` → stránka `/david-madali/`, `founder-cs.txt` → `/david-madali-cz/` (Elementor, HTML widget, celý obsah). Pod jméno přibyla věta „Every rocket was once a rock.“, jméno je tenčím řezem.
2. Aktualizovat, Elementor → Nástroje → Regenerovat soubory a data, W3 Total Cache → Purge All Caches.

## 10. 12. 2026: nová úvodní obrazovka s claimem (nahrazuje vložení z #81)

Nejdřív mergni madali.cz (odtud se bere nový snímek atlasu), potom tento PR, a pak vlož:

1. `home-en.html` celý do HTML widgetu na https://bohemiadefense.com/wp-admin/post.php?post=5581&action=elementor (Ctrl+A v poli s kódem, vložit).
2. `home-cs.html` celý do HTML widgetu na https://bohemiadefense.com/wp-admin/post.php?post=6312&action=elementor.

Co se mění: velký titulek „Every rocket was once a rock.“ (anglicky i na české stránce), pod ním jedna věta a odkaz na OreOrbit, mapa pod textem; články podle jazyka stránky; nový snímek atlasu.

Po vložení: Aktualizovat, Elementor → Nástroje → Regenerovat soubory a data, W3 Total Cache → Purge All Caches, a napiš „zkontroluj WordPress“.

## 10. 12. 2026: články jen v jazyce stránky, nový obrázek atlasu

„Latest analysis“ ukazovala vedle sebe českou a anglickou verzi téhož článku; teď EN stránka bere jen anglické a CS jen české. Obrázek OreOrbit je aktuální (`oreorbit-2026-11-28.jpg`).

1. `home-en.html` → Elementor 5581, widget HTML, celý soubor → Aktualizovat.
2. `home-cs.html` → Elementor 6312, totéž.
3. Elementor → Nástroje → Regenerovat soubory a data; W3 Total Cache → Purge All Caches.


## 7. 12. 2026: kniha

1. `home-en.html` → Elementor 5581 (https://bohemiadefense.com/wp-admin/post.php?post=5581&action=elementor), HTML widget, celý soubor (Ctrl+A, vložit). Nový čtvrtý řádek „The Quiet War“ s odkazem na /book/.
2. `home-cs.html` → Elementor 6312, totéž. Řádek „Na čem stojí evropská obrana“ s odkazem na /kniha/.
3. `founder-en.txt` → stránka `david-madali`, blok Vlastní HTML, celý blok. Nová položka knihy pod OreOrbit.
4. `founder-cs.txt` → stránka `david-madali-cz`, totéž.

Potom: Aktualizovat; u homepage Elementor → Nástroje → Regenerovat soubory a data; W3 Total Cache → Purge All Caches; napsat „zkontroluj WordPress“.

## 28. 11. 2026: tečková mapa zpět, zakladatel bez 450 000

Úvodní stránka má zpět interaktivní tečkovou mapu (PR #67, vloženo a ověřeno živě 28. 11.). Stránky zakladatele bez věty o 450 000 zobrazení na LinkedInu.

1. Stránka `david-madali` (EN): blok Vlastní HTML → nahradit celým `founder-en.txt` → Aktualizovat.
2. Stránka `david-madali-cz` (CS): totéž s `founder-cs.txt`.
3. W3 Total Cache → Purge All Caches.
4. Zkontrolovat živé stránky (`wp_check.py check --only founder-en,founder-cs`).

## 27. 11. 2026: střídmější úvodní stránka

Úvodní stránka bez úvodní animace, tečkové mapy, postupného zobrazování sekcí, pulzujících teček a září. Plány jsou řádky místo tří karet, bez čísel. Hero ukazuje jen 43 lokalit a 12 surovin (bez počítání). Nový nadpis plánů: „Start free, then add alerts or a review.“ / „Začněte zdarma, pak přidejte upozornění nebo posouzení.“

1. Elementor, stránka 5581 (EN): widget HTML → Cmd+A → vložit celý `home-en.html` → Aktualizovat.
2. Elementor, stránka 6312 (CS): totéž s `home-cs.html`.
3. W3 Total Cache → Purge All Caches.
4. Elementor → Nástroje → „Regenerovat soubory a data“.
5. Zkontrolovat živou stránku EN i CS (plány jako tři řádky; mapa je od 28. 11. zpět).

Stránky zakladatele (`founder-*.txt`) se nemění.

## 22. 11. 2026: Dependency Index na dvanácti surovinách

1. **`llms.txt`**: přes správce souborů ve VEDOS (client.vedos.hosting → Soubory / SFTP) do `/www/domains/bohemiadefense.com/` přepiš soubor obsahem [`llms.txt`](llms.txt).

Co se mění: index od verze 4 počítá všech dvanáct surovin (přibyl hořčík a mangan), takže dva řádky už neříkají „ten index minerals“ ani „tracked separately“. Stránky v WordPressu se nemění.

## 21. 11. 2026: podmínky Monitoringu a GDPR pro platící klienty

Právní stránky jsou nově v repu: [`legal-en.html`](legal-en.html) a [`legal-cs.html`](legal-cs.html). Starší kopie v `06 Weby/bohemiadefense.com (WordPress)/legal-page-*.txt` tím přestávají platit.

1. **EN `/legal/`**: Stránky → „Legal information“ → upravit, klikni na blok **Vlastní HTML**, v poli s kódem dej Cmd+A a vlož celý obsah `legal-en.html`.
2. **CS `/pravni-informace/`**: totéž se souborem `legal-cs.html`.
3. **Aktualizovat** a W3 Total Cache → **Purge All Caches**. Pak napiš „zkontroluj WordPress“.

Co se mění: nový oddíl `#monitoring` (podmínky předplatného: co klient dostane, cena jen odkazem na atlas a pokladnu, platba předem přes Stripe, zrušení kdykoli s během do konce zaplaceného měsíce, záruka vrácení peněz 30 dnů, odstoupení spotřebitele do 14 dnů, ČOI, omezení odpovědnosti, změny s 30denním předstihem). V GDPR (`#privacy`) je souhlas jen u pondělního přehledu zdarma; Monitoring má nově základ smlouva a účetní povinnost a jsou doplněni zpracovatelé Stripe, Calendly a GitHub a předávání do USA. Atlas (build 78) na oba oddíly odkazuje u platby („Podmínky“ · „Ochrana údajů“).

Ve Stripe (ručně, jednou):
- **Customer portal** → Cancellations: „Cancel at end of billing period“ (ne okamžitě), aby to sedělo s textem podmínek.
- **Payment Link** Monitoringu → Options → „Require customers to accept your terms of service“ a v Settings → Public details vyplň Terms of service `https://bohemiadefense.com/legal/#monitoring` a Privacy policy `https://bohemiadefense.com/legal/#privacy`.

## 12. 11. 2026: SEO/GEO

Čtyři věci k ručnímu vložení:

1. **Úvodní stránky**: `home-en.html` a `home-cs.html` (Elementor 5581 a 6312, postup níže). Nové je jen to, že nadpis „Founded by David Madali“ / „Zakladatel David Madali“ je vždy na jednom řádku (ověřeno na 320, 390 a 1280 px).
2. **JSON-LD pro celý web**: obsahem `jsonld-sitewide.html` nahraď celý ruční blok JSON-LD (postup v oddílu 3 níže; hledej dnes `"@id": "https://madali.cz/#person"`). Person a Organization mají nově rozšířené `knowsAbout` (témata s odkazy na Wikidata a Wikipedii), popis, místo a datum založení; WebApplication OreOrbit má `about`. Ceny a počty beze změny. Bez `alumniOf` (vysoká škola se nikde neuvádí).
3. **`llms.txt` v kořeni webu**: nahraj [`llms.txt`](llms.txt) přes správce souborů ve VEDOS (client.vedos.hosting → Soubory / SFTP) do `/www/domains/bohemiadefense.com/` (přepsat stávající). Nově obsahuje oddíl Questions and answers s odkazy přímo na jednotlivé odpovědi FAQ (EN i CS), oddíl Key facts (CRMA, čínská pauza do 10. 1. 2027), opravený řádek o čínských kontrolách a odkaz na 30minutový úvodní hovor (Calendly).
4. **Stránky zakladatele** (`david-madali`, `david-madali-cz`): z oddílu Background / Zkušenosti vypusť řádek s vysokou školou („University of Economics and Management, Prague … (Bc. 2025)“, v CS „VŠEM Praha … (Bc. 2025)“). Celý aktuální kód je v [`founder-en.txt`](founder-en.txt) a [`founder-cs.txt`](founder-cs.txt).

Potom W3 Total Cache → Purge All Caches a ověř `https://bohemiadefense.com/llms.txt`.

## 11. 11. 2026: podíly surovin podle USGS 2026 a IEA 2026 (build 57)

V `home-en.html` a `home-cs.html` má mřížka dvanácti surovin (atributy `data-share` / `data-pct`) nová čísla nejtěsnější fáze, stejná jako atlas: titan 70 % Čína, wolfram 79 % Čína, antimon 36 % Čína, kobalt >75 % Čína (rafinace; těžba v DR Kongu je 74 %), nikl 67 % Indonésie, grafit 94 % Čína. Ostatní beze změny. Postup vložení je stejný jako níže (celý kód do widgetu HTML, pak Purge All Caches). Stránky zakladatele („u devíti z nich ovládá Čína…“) a `jsonld-sitewide.html` platí dál.

## 11. 11. 2026: karta Monitoring (build 54)

V `home-en.html` a `home-cs.html` má karta „2 · Monitoring“ místo výčtu funkcí tři sliby jako atlas a stránky služeb (hlídáme nepřetržitě · ozveme se, když se něco změní, a každé pondělí · jedna otázka měsíčně, odpoví člověk do dvou pracovních dnů) a drobným písmem týdenní datový soubor. Postup vložení je stejný jako níže (celý kód do widgetu HTML, pak Purge All Caches).

## Úpravy z 6. 11. 2026

## Nejjednodušší cesta: celý kód úvodní stránky

Obě úvodní stránky jsou v **Elementoru** (EN stránka 5581, CS stránka 6312), kód je ve widgetu **HTML**.

1. Otevři [EN v Elementoru](https://bohemiadefense.com/wp-admin/post.php?post=5581&action=elementor), klikni na widget HTML, v poli s kódem dej Cmd+A a vlož celý obsah souboru [`home-en.html`](home-en.html).
2. Totéž pro [CS v Elementoru](https://bohemiadefense.com/wp-admin/post.php?post=6312&action=elementor) se souborem [`home-cs.html`](home-cs.html).
3. **Aktualizovat**, pak Elementor → Nástroje → Regenerovat soubory a data a W3 Total Cache → Purge All Caches.

Soubory vznikly z kódu, který na webu běžel 6. 11., a obsahují všechny změny níže (texty tarifů, 12 tónů, nový obrázek OreOrbit) a navíc: obrázky v původní podobě (W3 Total Cache je při vykreslení přepisoval na líné načítání), opravené počítání kliků na služby a LinkedIn a v CS „94 % Čína“ s mezerou. Mapa se nemění: všech 14 evropských lokalit z atlasu na ní už je.

Pasáže „najdi a nahraď“ níže platí jen pro ruční úpravu místo vložení celého kódu.

WordPress nemá Claude přístup, proto jsou tu přesné pasáže k ručnímu vložení. Každý text pod „Najdi“ je na stránce právě jednou (ověřeno na živém HTML).

## 0. Obrázek OreOrbit

Nic nedělej. Homepage bere obrázek z `https://madali.cz/oreorbit.jpg`; po merge PR v repu madali.cz se změní sám.

## 1. Stránka `home` (EN): blok Custom HTML

Otevři stránku v editoru, vyber blok Custom HTML (kód stránky), v něm hledej (Cmd+F) a nahrazuj:

**1.** Najdi:

```
With your email, also the Monday brief for your minerals and the full evidence data.
```

Nahraď:

```
With your email, also the Monday brief for your minerals and all live-data panels in full.
```

**2.** Najdi:

```
Deadline reminders 30, 14 and 7 days ahead, and a personal Monday edition for your minerals.
```

Nahraď:

```
A personal Monday edition, deadline reminders 30, 14 and 7 days ahead, alerts when a site for your minerals goes quiet, starts up or shows a sulphur dioxide spike, and every Monday a data file (CSV) with the history behind it.
```

**3.** Najdi:

```
Monitoring starts with your email;
```

Nahraď:

```
Monitoring starts on the atlas: choose your minerals and pay by card;
```

**4.** Najdi:

```
ORDER = ["ree", "ti", "w", "sb", "ga", "ge", "li", "co", "ni", "gr"]
```

Nahraď:

```
ORDER = ["ree", "ti", "w", "sb", "mg", "mn", "ga", "ge", "li", "co", "ni", "gr"]
```

**5.** Najdi:

```
PENT = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22]
```

Nahraď:

```
PENT = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22, 24, 27]
```

## 2. Stránka `cs` (CZ): blok Custom HTML

**1.** Najdi:

```
plná data důkazů.
```

Nahraď:

```
všechny panely živých dat v&nbsp;plném rozsahu.
```

**2.** Najdi:

```
osobní pondělní vydání pro vaše suroviny.
```

Nahraď:

```
osobní pondělní vydání pro vaše suroviny, upozornění, když lokalita vašich surovin ztichne, rozjede se nebo u&nbsp;ní vyskočí oxid siřičitý, a&nbsp;každé pondělí datový soubor (CSV) s&nbsp;historií.
```

**3.** Najdi:

```
Monitoring začíná e-mailem,
```

Nahraď:

```
Monitoring spustíte v&nbsp;atlasu výběrem surovin a&nbsp;platbou kartou,
```

**4.** Najdi:

```
ORDER = ["ree", "ti", "w", "sb", "ga", "ge", "li", "co", "ni", "gr"]
```

Nahraď:

```
ORDER = ["ree", "ti", "w", "sb", "mg", "mn", "ga", "ge", "li", "co", "ni", "gr"]
```

**5.** Najdi:

```
PENT = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22]
```

Nahraď:

```
PENT = [0, 3, 5, 7, 10, 12, 15, 17, 19, 22, 24, 27]
```

`&nbsp;` je úmyslně: je to nedělitelná mezera po jednopísmenném slově.

## 3. Strukturovaná data pro Google (celý web)

Na všech stránkách (home, cs, david-madali, david-madali-cz) je stejný blok `<script type="application/ld+json">`, který uvádí **Monitoring za 390 EUR** a OreOrbit jako atlas **„ten critical minerals“**. Není to Rank Math (ten má `class="rank-math-schema"`); je vložený ručně, nejspíš v pluginu pro kód v hlavičce/patičce (WPCode / Insert Headers and Footers) nebo v nastavení šablony.

1. Najdi ten blok: hledej text `"price": "390"`.
2. Nahraď **celý** blok od `<script type="application/ld+json">` po `</script>` obsahem souboru [`jsonld-sitewide.html`](jsonld-sitewide.html).

Změny v bloku: Monitoring `49` EUR; OreOrbit „twelve critical minerals“; u Readiness review je cena vypuštěná (4 900 € už neplatí, potvrzeno 6. 11.); vypuštěné `alumniOf` (univerzita: pravidlo „never mention the Ing. studies“); do oborů přibyly Magnesium a Manganese.

## 4. Po uložení

- W3 Total Cache → **Performance → Purge All Caches**.
- Napiš Claudovi „zkontroluj WordPress“: stáhne stránky a ověří všechny změny.
- Volitelně: [Rich Results Test](https://search.google.com/test/rich-results) na `https://bohemiadefense.com/`.
