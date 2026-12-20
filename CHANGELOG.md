# Versionslogg

## 0.3.3

- Säkringsvaktens statusbricka är nu också brytare. Aktivering kräver bekräftelse.
- Sensorhälsan visas som en kompakt räknare i sidhuvudet med utfällbara rapportåldrar.
- Nätimport, nätexport, solproduktion och sensorer i hälsolistan öppnar Home Assistants egen entitetsdialog.
- Händelseloggen sparar de senaste 50 händelserna lokalt. En ny installation saknar äldre historik.
- Omstart upprepar inte oförändrad vaktstatus. Räknaren tar hänsyn till valfria sensorer och rapportålder utgår från HA:s klocka.
- Spärren mot upprepade stoppförsök läses tillbaka före molnanrop.

## 0.3.2

- **Reglage i Lastbalansering:** administratörer kan aktivera säkringsvakten efter bekräftelse eller stänga av den direkt. Aktivering kräver ett matchande Better Tibber-fordon. Valet sparas över omstart.
- **Tydligare fasstaplar:** panelen visar varför en grå stapel bara visar nätström, till exempel vid nätexport, för gamla laddboxvärden eller mer än 15 sekunders skillnad mellan mättiderna.
- **Ny integrationsikon:** hus, sköld och elbil. Ikonen följer med installationen till Home Assistants integrationsvy.

**Uppdatering:** Home Assistant 2026.12.0 eller senare. Uppdatera via HACS eller Marketplace och starta om Home Assistant. Befintliga sensorval och säkringsvaktens inställning behålls. Vid ny installation är vakten av.

**Oförändrat:** Inga nya laddkommandon, ändrade gränsvärden eller automatisk återstart av laddning. En redan skickad stoppbegäran kan fortfarande verkställas. Säkringsvakten ersätter inte ordinarie elektriska skydd.

**Verifiering:** Automatiska tester för panelen, administratörsbehörighet, bekräftelse, Tibber-matchning och avstängning kördes lokalt med syntetiska värden. Inget fysiskt laddstopp har provats med denna version.
