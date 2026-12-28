# Ekole V2 — raccordement des illustrations existantes

L'outil `tools/media_v2.py` ne génère, ne télécharge, ne publie ni ne modifie aucune illustration ou source. Il fonctionne sans service distant et sans base de données nouvelle. Il ne substitue aucun nouveau processus de publication aux ateliers du propriétaire.

## 1. Inventorier les sources

Au choix, fournir le dépôt Iconik, l'ancien dépôt Atelier-Images ou leur sous-dossier direct de données correspondant au pack. Un même dossier physique n'est inspecté qu'une fois. Le script distingue :

- les slots déclarés dans les `RESSOURCES_VISUELLES.json` du pack ;
- les plans CSV propriétaires `PLAN-*.csv`, par scène et thème ;
- les images canoniques et variantes au chemin du portail ;
- les images produites dans `lots`, `-lots`, collections par moteur, comparaisons et grades versionnés G1–G5 ;
- les traces SHA-256 d'images et de versions de prompts, jamais assimilées à une image physique ;
- le format réel, les dimensions, la taille, le SHA-256 et le décodage complet du raster (si Pillow est disponible).

L'identité est pack + cours + slot + thème + variante + SHA-256. La casse des IDs dans les lots Pastorale est raccordée aux IDs du pack, sans écrire un manifeste. Deux images différentes ne sont jamais choisies automatiquement. Un fichier invalide, une trace d'approbation divergente, un lien symbolique, une extension incompatible ou une version de prompt contradictoire empêchent l'éligibilité à la revue privée. Une trace interne de version n'établit pas à elle seule que le prompt correspond à la dernière version du cours.

Exemple PowerShell 7, depuis un emplacement de travail privé, distinct des dépôts (adapter les chemins à son poste) :

```powershell
$racine = 'C:\mycode\Ekole'
$revue  = Join-Path $HOME 'Ekole-Revue-Privee'
New-Item -ItemType Directory -Force -Path $revue | Out-Null
$outil  = Join-Path $racine 'Ekole\tools\media_v2.py'
$pack   = Join-Path $racine 'Ekole-Quebec'
$iconik = Join-Path $racine 'Iconik'
$rapport = Join-Path $revue 'inventaire-quebec-camping.json'
python $outil inventory --pack-root $pack --bank $iconik --theme camping --output $rapport
if ($LASTEXITCODE -ne 0) { throw 'Inventaire refusé' }

$d = Get-Content -Raw -LiteralPath $rapport | ConvertFrom-Json
$d.summary
$possibles = @($d.rows | ForEach-Object { $_.candidates } | Where-Object { $_.eligible_private_staging })
$possibles | Format-List course_id,slot,theme,variant,path,candidate_id
```

Le filtrage `--theme` est facultatif. Pour le canonique seulement, utiliser `--theme canonique`. Plusieurs `--bank` sont acceptés, dans le même ordre pour l'inventaire et la revue. Le rapport complet inclut les scènes sans fichier et les rasters refusés.

## 2. Revue privée de choix explicites

Après avoir examiné une image dans l'atelier d'origine, recopier manuellement son `candidate_id` issu du rapport. Ne choisir qu'une image par scène et thème ; plusieurs choix pour des scènes différentes sont possibles.

```powershell
$id = Read-Host 'Identifiant du candidat choisi (candidate_id)'
$c = @($possibles | Where-Object candidate_id -eq $id)
if ($c.Count -ne 1) { throw 'Choix absent ou ambigu' }
$selection = Join-Path $revue 'selection.json'
$s = $d.selection_template
$s.choices = @(@{
  course_id = $c[0].course_id; slot = $c[0].slot; theme = $c[0].theme
  candidate_id = $c[0].candidate_id; sha256 = $c[0].sha256
})
$s | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $selection -Encoding utf8
$destination = Join-Path $revue ("revue-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
python $outil stage --pack-root $pack --bank $iconik --selection $selection --output-dir $destination
if ($LASTEXITCODE -ne 0) { throw 'Revue refusée' }
Invoke-Item -LiteralPath (Join-Path $destination 'index.html')
```

La sélection est relue et l'inventaire reconstruit avant toute copie, pour empêcher une sélection périmée. Chaque raster est revalidé et copié à l'octet près. La sortie est un nouveau dossier de revue locale autonome : images, `index.html` et `manifest.json` avec provenance relative et empreintes. La copie est transactionnelle au niveau du dossier temporaire ; aucun écrasement de sortie. Aucun prompt brut, aucune URL externe, aucun identifiant apprenant. Le mode `PRIVATE_REVIEW_NEVER_PUBLISH` n'est pas un export élève. Ne pas transférer le dossier vers un portail.

Le décodage complet exige Pillow déjà disponible dans l'interpréteur utilisé (dépendance de l'atelier Iconik). Sans Pillow, l'inventaire signale les contrôles d'en-tête, mais aucune image n'est éligible à la copie de revue.

## 3. Raccordement aux autorités existantes

- **Image canonique**, slot déclaré seulement : prendre le fichier local `images/<nom>` de la revue, ouvrir l'atelier enseignant Ekole, choisir le cours et le slot exacts puis déposer le fichier dans l'onglet des visuels. L'API existante appelle `visuals.save_image` qui dépose un fichier non publié, refuse un remplacement non confirmé et invalide l'ancienne revue si nécessaire. La publication et le retrait restent des actions manuelles séparées, via la confirmation de revue. Une illustration issue d'un thème ne devient pas automatiquement canonique.
- **Variante thématique Québec** : procéder dans la galerie de révision d'Iconik/Atelier ; le workflow propriétaire `revision.py` / `variantes.py` contrôle la validation du WebP, l'empreinte et l'intégration vers le thème précis, et demande un remplacement explicite si nécessaire. La V2 n'écrit directement dans aucun dossier `publications`.
- **Grade Pastorale** : dans le comparateur propriétaire, sélectionner l'identité et la version exactes, vérifier le plan puis demander la publication manuelle G1/G2/G3 par `pastorale_publication.py`. Cette voie crée/complète le manifeste de slot selon les contrats propriétaires et trace la provenance. Un slot présent uniquement dans un CSV n'est pas encore déposable dans l'atelier enseignant. Les grades G4/G5 restent proposés pour revue privée ; aucune publication n'est ajoutée. La publication du média ne valide ni le cours ni son contenu théologique.
- Les personnages/avatars utilisent leurs propres contrats `personnages.py`, `personnages_libres.py` et `personnages_atelier.py`, distincts des illustrations de leçons. Ne pas relier par simple proximité de nom de fichier.

## Résultats constatés dans le SmartDump

- Québec : 202 cours, 400 slots déclarés sur 200 Kristals, 4 000 scènes thème/slot planifiées (10 thèmes), 400 positions canoniques sans raster inspecté.
- Pastorale : 32 cours, 64 slots de plan, 768 scènes style/slot (12 styles), aucun manifeste de slots créé automatiquement.
- Aucun raster physique de cours dans les chemins inspectés dans les snapshots ; ces chiffres ne disent rien de l'existence réelle des fichiers sur le poste.
- Les essais synthétiques testent de vrais PNG décodés, le SHA-256, la copie, la sélection de variantes et le raccordement au dépôt canonique existant, ainsi que les refus. Ils ne qualifient pas le rendu pédagogique, la production de médias réels ni la publication.

```powershell
python (Join-Path $racine 'Ekole\tests\test_media_v2.py') -v
```
