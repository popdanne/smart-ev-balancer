# Smart EV Balancer

[![Senaste version](https://img.shields.io/github/v/release/popdanne/smart-ev-balancer?label=Senaste%20version&color=137e5f)](https://github.com/popdanne/smart-ev-balancer/releases/latest)

[Läs senaste versionsanteckningarna](https://github.com/popdanne/smart-ev-balancer/releases/latest) · [Alla versioner](https://github.com/popdanne/smart-ev-balancer/releases)

Brickan visar senast publicerade version. I HACS ser du vilken version du har installerat.

![Smart EV Balancer: hus, sköld och elbil](custom_components/smart_ev_balancer/brand/icon.png)

Testversion för Home Assistant med trefasövervakning och en valfri säkringsvakt för 3 × 16 A. Avsedd som kompletterande övervakning. Molnanrop kan dröja eller utebli. Behåll installationens ordinarie elektriska skydd. Ingen automatisk start, strömreglering eller ändring av laddboxinställningar.

## Installation via HACS

Kräver Home Assistant 2026.12.0 eller senare. Säkringsvakten är avstängd från början.

1. Lägg till https://github.com/popdanne/smart-ev-balancer som anpassat förråd av typen Integration i HACS. Ladda ner och starta om Home Assistant.
2. Välj Inställningar → Enheter och tjänster → Lägg till integration → Smart EV Balancer. Börja med endast mätning. Välj L1–L3 från nätmätaren i A samt laddboxens effekt i W eller kW, fordonsanslutning och kontaktor som binära sensorer. Kontrollera att på betyder ansluten respektive sluten.
3. Välj valfritt laddboxens tre fasströmmar, solproduktion, nätimport och nätexport. Kontrollera panelen Lastbalansering med administratörskonto. Uppdelningen av faser bygger på antagen fasordning och är bara en uppskattning. Grå staplar visar endast nätström.
4. För automatiska stopp behöver [Better Tibber](https://github.com/Donkie/better-tibber) installeras separat och vara inloggad i samma HA-instans. Adaptern är skriven för 0.5.0 och använder interna funktioner och ett inofficiellt moln-API. Kontrollera kompatibiliteten före uppdateringar. Exakt ett konto och ett identifierat fordon stöds. Kontrollera i Tibber att rätt bil styr rätt laddbox.
5. Under integrationens meny väljer du Konfigurera om, väljer fordon, eventuell iPhone via HA Companion och bekräftar automatiska stopp. Bekräfta på nytt vid omkonfigurering. Kritiska notiser kräver tillstånd i iOS. Inga användarlösenord sparas av Smart EV Balancer.

## Panel och historik

Sensorhälsan räknar valda sensorer med aktuella värden. Sex obligatoriska sensorer ger som bäst 6/6 och alla valda ger 12/12. Öppna listan för rapportålder och klicka på en vald sensor för HA:s entitetsdialog. Historik beror på vad Recorder sparar.

Händelseloggen sparar upp till 50 händelser lokalt och tas bort med integrationen. Loggen sparas med fem sekunders fördröjning. Vid oväntat avbrott kan de senaste raderna saknas. Spärren för obekräftade stopp sparas och kontrolleras separat före stoppförsöket.

## Reglage i Lastbalansering

En administratör kan stänga av vakten direkt i panelen. Aktivering kräver bekräftelse och det redan valda Better Tibber-fordonet. Valet sparas över omstart. En stoppbegäran som redan skickats kan fortfarande verkställas. Kontrollera därför laddstatus i Tibber vid ett pågående ingripande.

## Beteende

Vid ansluten bil, sluten kontaktor och mer än 0,1 kW begär vakten ett stopp vid över 16 A direkt eller minst 15,5 A under 10 sekunder på samma fas. Källrapporterna måste täcka perioden. Nätdata får vara högst 15 sekunder gamla, laddboxdata högst 35 sekunder. Över 16 A på en färsk fas kan utlösa stopp även om en annan fas saknas. För regeln på 10 sekunder krävs aktuella värden från alla tre faserna. Övervakning innebär inte att Tibber garanterar ett stopp.

Vid aktivering finns vakten kvar efter omstart. Ett obekräftat stopp spärrar vidare försök även efter omstart. Kontrollera bilen och Tibber, spara med automatiska stopp av och aktivera sedan igen för att återställa. Tibbers schema kan behöva återaktiveras manuellt. Vid inaktivering eller avinstallation kan redan skickade kommandon fortfarande verkställas.

## Uppdatering och borttagning

Använd GitHub Releases med versionsnummer som matchar manifestet. Uppdatera via HACS och starta om HA. Behåll domänen smart_ev_balancer. Installera inte över en separat simulator med samma integrationsdomän. Avinstallera genom att ta bort konfigurationsposten, därefter HACS-paketet. Better Tibber hanteras separat.

## Teststatus

Lokala tester med syntetiska sensorvärden. Ingen verklig installation på Green validerad. Kör python3 -m unittest discover -s tests och i en HA-miljö python -m tests.ha_smoke. Före stabil utgivning krävs kontroll av HACS-installation, panel, notifieringar och ett övervakat stopp med säkra testförhållanden. Skapa ingen fysisk överlast.

## Säkringsvakten i andra dashboards

Välj sensorn Smart EV Balancer Säkringsvakt i ett vanligt HA-kort. Kontrollera entitets-ID efter installation eftersom HA behåller tidigare ID och kan lägga till ett suffix vid namnkonflikt.

```yaml
type: tile
entity: sensor.smart_ev_balancer_fuse_guard
name: Säkringsvakt
icon: mdi:shield-car
```

Automationer använder de fasta tillstånden `off`, `idle`, `monitoring`, `pending`, `error`, `stale` och `tibber_unavailable`. Attributet `armed` anger om automatiska stopp är aktiverade. `last_event` beskriver det senaste ingripandet under aktuell körning. `monitoring` betyder att laddning övervakas och att den lokala Tibber-kopplingen finns. Det garanterar inte att molnet tar emot ett stoppkommando.

## Belastning och felsökning

Sensorn skriver status när tillstånd eller senaste händelse ändras. Den innehåller inga kopior av mätserierna. Vakten läser sex befintliga HA-tillstånd vid ändringar och varannan sekund när den är aktiverad. Det gör att även oförändrade men nyrapporterade värden kan användas. Vid avstängd vakt registreras inga mätlyssnare eller tidsintervall. Ett fel efter ett stopp blockerar ytterligare försök.

Panelen använder HA:s befintliga WebSocket och begär mätvärden var femte sekund när den visas samt vid statusändringar. Anropet kräver administratör. Varje öppen, synlig panel hämtar separat. Inga nya nätverksportar, databaser eller externa processer krävs. Better Tibber har egna anrop utanför denna integration.

Kör även node tests/panel.cjs för att testa panelens uppdateringar utan en faktisk webbläsare.
