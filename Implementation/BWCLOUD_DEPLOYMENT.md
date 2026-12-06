# bwCloud-Deployment der ADHS-Demo

Diese Anleitung ist auf die kleine Start-VM mit **1 vCPU und 1 GB RAM**
zugeschnitten. Das Qwen-Modell läuft nicht auf der VM, sondern über die KIT
KI-Toolbox. Lokal laufen das Web-Frontend, FastAPI, spaCy und Tesseract-OCR.

Die Demo speichert Sitzungen weiterhin nur im Arbeitsspeicher des Backends und
im vorhandenen Browser-`sessionStorage`. Es gibt bewusst **keine zeitbasierte
Löschung**. Ein Neustart des Backend-Containers oder der VM löscht die
serverseitigen In-Memory-Sitzungen.

## 1. SSH-Schlüssel unter Windows erstellen

PowerShell öffnen:

```powershell
ssh-keygen -t ed25519 -f "$HOME\.ssh\bwcloud_adhs_demo"
```

Die Passphrase ist optional. Es entstehen:

- `bwcloud_adhs_demo`: privater Schlüssel, niemals weitergeben
- `bwcloud_adhs_demo.pub`: öffentlicher Schlüssel für bwCloud

Öffentlichen Schlüssel anzeigen:

```powershell
Get-Content "$HOME\.ssh\bwcloud_adhs_demo.pub"
```

## 2. Im bwCloud-Portal anmelden

1. `https://portal.bwcloud-os.de/` öffnen.
2. Als Heimateinrichtung **Karlsruher Institut für Technologie** auswählen.
3. Falls eine Region gewählt werden muss: **Karlsruhe** auswählen.
4. **bwIDM / OpenID Connect** als Anmeldeverfahren auswählen.
5. Mit dem KIT-Account anmelden.
6. Bei der ersten Anmeldung die Nutzungsbedingungen für **bwCloud-OS Gen3**
   bestätigen.
7. Oben links kontrollieren, dass das richtige Projekt und die Region
   Karlsruhe ausgewählt sind.

## 3. SSH-Schlüssel importieren

Im linken Menü:

1. **Project → Compute → Key Pairs** öffnen.
2. **Import Public Key** anklicken.
3. Name: `adhs-demo-key`.
4. Key Type: `SSH Key`.
5. Den vollständigen Inhalt von `bwcloud_adhs_demo.pub` einfügen.
6. **Import Public Key** bestätigen.

## 4. Eigene Security Group erstellen

Die Anwendung benötigt nur SSH, HTTP und HTTPS. Die Ports 5173 und 8000 dürfen
nicht öffentlich geöffnet werden.

1. **Project → Network → Security Groups** öffnen.
2. **Create Security Group** auswählen.
3. Name: `adhs-demo-web`.
4. Beschreibung: `SSH eingeschränkt, Webzugriff 80/443`.
5. Gruppe erstellen und anschließend **Manage Rules** öffnen.
6. Vorhandene ausgehende Egress-Regeln beibehalten.
7. Eingehende Regeln wie folgt anlegen:

| Regel | Richtung | Port | Quelle |
|---|---|---:|---|
| SSH | Ingress | 22/TCP | eigene öffentliche IPv4 als `/32` |
| HTTP | Ingress | 80/TCP | `0.0.0.0/0` |
| HTTPS | Ingress | 443/TCP | `0.0.0.0/0` |
| HTTP IPv6 | Ingress | 80/TCP | `::/0` |
| HTTPS IPv6 | Ingress | 443/TCP | `::/0` |

Beispiel für eine eigene IPv4: `198.51.100.24/32`. Nicht dieses Beispiel
übernehmen, sondern die aktuelle öffentliche IP des eigenen Anschlusses
eintragen. Wenn sich die eigene IP ändert, muss die SSH-Regel angepasst werden.

Für den ersten Aufbau kann SSH notfalls kurzzeitig von `0.0.0.0/0` erlaubt
werden. Nach erfolgreicher Anmeldung sollte die Regel sofort wieder auf die
eigene `/32`-Adresse eingeschränkt werden.

## 5. VM anlegen

1. **Project → Compute → Instances** öffnen.
2. **Launch Instance** anklicken.
3. Register **Details**:
   - Instance Name: `adhs-demo`
   - Count: `1`
4. Register **Source**:
   - Boot Source: Image
   - Ubuntu 24.04 LTS auswählen
   - Falls eine Volume-Größe abgefragt wird: mindestens 20 GB, besser 30 GB
5. Register **Flavor**:
   - den verfügbaren Flavor mit 1 vCPU und 1 GB RAM auswählen
6. Register **Networks**:
   - das öffentliche Standardnetz der Region Karlsruhe auswählen
7. Register **Security Groups**:
   - `default` entfernen, wenn dort SSH für alle Adressen geöffnet ist
   - ausschließlich `adhs-demo-web` auswählen
8. Register **Key Pair**:
   - `adhs-demo-key` auswählen
9. **Launch Instance** anklicken.
10. Warten, bis der Status `Running` lautet.

In der Instanzübersicht die öffentliche IP notieren. In den Instanzdetails auch
den automatisch vergebenen FQDN notieren. Für HTTPS wird der FQDN benötigt,
beispielsweise:

```text
adhs-demo.PROJEKT.vm.ka.bwcloud-os-instance.de
```

Der echte Projektname und damit der echte FQDN unterscheiden sich von diesem
Beispiel.

Falls die Instanz nur eine öffentliche IPv6-Adresse und keine eingehend
erreichbare IPv4-Adresse erhält, kann die Demo aus Netzen ohne IPv6 nicht
geöffnet werden. In diesem Fall im bwCloud-Supportportal IPv4-Ingress anfragen
oder – falls im Projekt verfügbar – eine Floating IPv4 zuweisen.

## 6. Per SSH verbinden

In PowerShell:

```powershell
ssh -i "$HOME\.ssh\bwcloud_adhs_demo" ubuntu@OEFFENTLICHE_IP
```

Beim ersten Verbindungsaufbau den Host-Fingerprint nach Abgleich bestätigen.

## 7. Swap für die kleine VM aktivieren

Mit nur 1 GB RAM kann der erstmalige Docker-Build sonst wegen Speichermangel
abbrechen. Auf der VM:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
free -h
```

Damit Swap nach einem Neustart wieder aktiv wird:

```bash
sudo nano /etc/fstab
```

Am Ende diese Zeile ergänzen:

```text
/swapfile none swap sw 0 0
```

Speichern mit `Strg+O`, Enter, schließen mit `Strg+X`.

## 8. Docker installieren

```bash
sudo apt update
sudo apt -y upgrade
sudo apt install -y docker.io docker-compose-v2 unzip git
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"
```

Danach abmelden:

```bash
exit
```

Anschließend erneut per SSH verbinden. Test:

```bash
docker --version
docker compose version
```

## 9. ZIP vom Windows-PC auf die VM übertragen

PowerShell lokal im Ordner mit der ZIP-Datei öffnen:

```powershell
scp -i "$HOME\.ssh\bwcloud_adhs_demo" ".\ADHS_Analyse_bwCloud_Demo.zip" ubuntu@OEFFENTLICHE_IP:/home/ubuntu/
```

Danach auf der VM:

```bash
unzip ADHS_Analyse_bwCloud_Demo.zip
cd ADHS_Analyse_bwCloud_Demo
```

Alternativ kann derselbe Ordner aus dem KIT-GitLab über einen Deploy Key geklont
werden.

## 10. KIT-KI-Toolbox konfigurieren

```bash
cp backend/.env.example backend/.env
nano backend/.env
```

Mindestens den echten Token einsetzen:

```dotenv
KI_TOOLBOX_API_KEY=HIER_DEN_ECHTEN_TOKEN_EINTRAGEN
KI_TOOLBOX_BASE_URL=https://ki-toolbox.scc.kit.edu/api/v1
KI_TOOLBOX_MODEL=kit.qwen3.5-397b-A17b
KI_TOOLBOX_TIMEOUT=300
KI_TOOLBOX_BATCH_SIZE=8
KI_TOOLBOX_MAX_WORKERS=1
KI_TOOLBOX_REPORT_MAX_TOKENS=5000
OCR_LANG=deu+eng
OCR_DPI=150
MAX_TEXT_CHARS=50000
REPORT_PIPELINE=legacy
```

Für die interaktive Midterm-Demo kann stattdessen der experimentelle
V3.1-Kandidatenadapter aktiviert werden. Voraussetzung ist das bereits
trainierte Artefakt in `evaluation_results/`:

```dotenv
REPORT_PIPELINE=v31_demo
REPORT_V31_ALLOW_CANDIDATE=true
REPORT_V31_ARTIFACT_PATH=/code/evaluation_results/report_v3_1_candidate_20260726a.json
KI_TOOLBOX_EMBEDDING_MODEL=kit.qwen3-embedding-8b
```

Die vollständige Aktivierungs- und Prüfanleitung steht in
`VERSION_3_1_2_DEMO_ADAPTER.md`. Der Modus ist nicht für formale Lockbox- oder
Final-Test-Läufe vorgesehen.

Datei schützen:

```bash
chmod 600 backend/.env
```

## 11. Domain konfigurieren

```bash
cp deploy.env.example deploy.env
```

Datei öffnen:

```bash
nano deploy.env
```

Eintragen:

```dotenv
APP_DOMAIN=DER_ECHTE_BWCLOUD_FQDN
```

Wichtig:

- bei `APP_DOMAIN` kein `https://` und keinen Pfad eintragen
- Die Demo besitzt bewusst keinen Browser-Login. Der Link ist daher technisch
  öffentlich erreichbar und darf nur mit synthetischen bzw. freigegebenen
  Demonstrationsdaten verwendet werden.

Anschließend:

```bash
chmod 600 deploy.env
```

## 12. Konfiguration prüfen und Images bauen

```bash
docker compose config
```

Die beiden eigenen Images wegen des knappen RAMs nacheinander bauen:

```bash
docker compose build backend
docker compose build frontend
docker compose pull caddy
```

Der erste Build kann mehrere Minuten dauern. Der aktivierte Swap verhindert,
dass die VM bei kurzfristigem Mehrbedarf sofort Prozesse beendet.

## 13. Demo starten

```bash
docker compose up -d
docker compose ps
```

Logs prüfen:

```bash
docker compose logs --tail=200
```

Erwartet werden drei Container:

- `backend`: FastAPI, OCR und Verbindung zur KIT KI-Toolbox
- `frontend`: gebautes React-Frontend über Nginx
- `caddy`: HTTPS und Reverse Proxy

Nun im Browser öffnen:

```text
https://DER_ECHTE_BWCLOUD_FQDN
```

Die Seite öffnet sich ohne Benutzername und Passwort.

## 14. Funktion prüfen

1. Landingpage öffnen.
2. Mit einer kleinen synthetischen TXT-Datei testen.
3. Danach eine synthetische PDF mit Textlayer testen.
4. Erst anschließend OCR mit einem Scan testen.
5. Währenddessen Logs beobachten:

```bash
docker compose logs -f --tail=100 backend
```

Wenn im Frontend „KIT-Qwen nicht erreichbar“ erscheint:

```bash
docker compose exec backend python -c "from app.ml.inference_llm import adhd_engine; print(adhd_engine.client.test_connection())"
```

Bei `False` Token, Modellname, ausgehende Netzwerkverbindung und Erreichbarkeit
der KI-Toolbox prüfen.

## 15. Betrieb und Fehlerbehebung

Status:

```bash
docker compose ps
free -h
df -h
```

Neustart:

```bash
docker compose restart
```

Nach Änderungen neu bauen:

```bash
docker compose build backend
docker compose build frontend
docker compose up -d
```

Komplett stoppen:

```bash
docker compose down
```

Bei einem Backend- oder VM-Neustart gehen die serverseitigen In-Memory-Sessions
verloren. Die bestehende Browserhistorie bleibt entsprechend dem ursprünglichen
Frontend-Verhalten im `sessionStorage` erhalten.

## Ressourcenhinweis

Die Konfiguration ist bewusst reduziert:

- Qwen wird remote aufgerufen, daher keine GPU und kein lokales Torch
- OCR mit 150 DPI
- maximal ein paralleler KI-Toolbox-Request
- maximal eine laufende Analyse
- maximal 8 Dateien, 10 MB je Datei, 40 MB insgesamt
- maximal 10 Seiten pro PDF
- Backend maximal 640 MB, Nginx und Caddy jeweils 64 MB

Das ist für eine kleine synthetische Projektdemo realistisch, aber nicht für
mehrere gleichzeitige Interviewteilnehmer oder einen produktiven Betrieb.
