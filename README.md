# Iron Arena

Picchiaduro 3D per iOS (Swift + RealityKit). Personaggi originali, costruiti
con Blender da script a partire dai dati CC0 di MakeHuman.

## Lottatori
- **Ren Kurogane**: maestro veterano, gi scuro, stile duro e potente.
- **Vera Moretti**: kickboxer, veloce e tecnica.

## Struttura
- `blender/`: script Blender (eseguiti con il modulo Python `bpy`, senza interfaccia)
  - `mhbuild.py`: corpo, scheletro, pesi, occhi, capelli, vestiti
  - `sculpt.py`: scultura anatomica procedurale (muscoli, vene) per la normal map
  - `fighters/*.json`: configurazione di ogni lottatore
- `third_party/makehuman/`: mesh, scheletro e target MakeHuman (licenza CC0)
- `docs/renders/`: anteprime
- `ios/`: app Swift + RealityKit (in arrivo)

## Anteprime
```bash
pip install bpy
python blender/sculpt_preview.py -- blender/fighters/ren.json docs/renders
```

## Provare l'app su iPhone
Serve un Mac con Xcode (con il tuo Apple ID in Xcode > Impostazioni > Account) e
l'iPhone con la Modalita' sviluppatore attiva.

**Da Xcode:** apri `ios/IronArena.xcodeproj`, in *Signing & Capabilities* scegli il tuo
Team (e, se serve, cambia il Bundle Identifier in qualcosa di unico), seleziona l'iPhone
in alto e premi Play. Per la Release: Product > Scheme > Edit Scheme > Run > Build Configuration > Release.

**Da terminale:**
```bash
./scripts/run_on_iphone.sh "iPhone di Salvatore"
```

Comandi in gioco: joystick a sinistra (avanti/indietro), PUGNO, CALCIO, GUARDIA (tieni premuto).
