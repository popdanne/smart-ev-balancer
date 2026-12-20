# Versionslogg

## 0.3.5

- Ny valfri rad **Nätförbrukning** ovanför **Laddbox** i Lovelace-kortet. Den visar importerad effekt i kW, eller ett streck vid nätexport eller saknad mätdata.
- **Visa nätförbrukning** finns i kortets grafiska redigerare och påverkar bara den raden. På befintliga kort behöver du slå på den. Nya kort har visningen på som standard.
- Kortet använder integrationens befintliga nätimportsensor. Ingen ändring av säkringsvakten eller laddstyrningen.

**Uppdatering:** Home Assistant 2026.12.0 eller senare. Uppdatera via HACS, starta om Home Assistant och ladda om webbläsaren.

## 0.3.4

- Nytt skrivskyddat Lovelace-kort för nätström per fas, laddeffekt och säkringsvaktens status. Kortet installeras med integrationen, väljs i HA:s kortväljare och har visuell redigering för bland annat sensorval och visningsskala.
- Vid nätexport visas fasstaplarna i grått och den totala exporten under dem. Stöd för både positiva och negativa värden från en separat exportsensor; saknad exportdata visas som okänd.
- Panelen Lastbalansering följer Home Assistants ljusa och mörka tema. Kort, staplar, sensorhälsa och händelselogg byter färg direkt.
- Säkringsvaktens logik, sensorval och gränsvärden är oförändrade.

**Uppdatering:** Home Assistant 2026.12.0 eller senare. Uppdatera via HACS, starta om Home Assistant och ladda om webbläsaren. Ingen separat dashboardresurs behövs.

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
