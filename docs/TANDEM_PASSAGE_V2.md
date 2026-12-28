# Tandem : passage continu privé (V2)

Ce raccordement **réutilise** Kontexte (missions/cartes), Kompose (plan),
Akor (revue), Kamel (impression facultative), Orgo (exécution autorisée et
observations d'équipe), Inkuisite (revue de grilles) et le registre
`tandem/portfolio_ledger.py` d'Ékole. Aucun service ou registre concurrent,
aucune obligation d'adopter une nouvelle base de classe.

La préparation de cartes reste limitée par le propriétaire : sur le snapshot
de référence, **17 missions / 92 étapes**, dont 7 missions (63 étapes)
éligibles aux cartes sécurisées; les 10 autres restent disponibles sous
forme de brouillon de revue, et **sans cartes**. Une proposition de cours ne
devient pas association officielle avant une décision de l'enseignant dans Orgo.

## 1. Préparer le dossier

Le point d'entrée du pack résout les dépôts et place les rapports hors Git
et hors des serveurs statiques. En cas d'utilisation directe du script
`tools/tandem_handoff_v2.py`, choisir un dossier de travail privé hors
de **tous** les dépôts et des racines servies, protégé par les ACL du poste.

Le sous-programme :

```text
python tools/tandem_handoff_v2.py prepare --kontexte PATH --kompose PATH --akor PATH --quebec PATH --mission fete-sorciere --kamel PATH --out PRIVATE_NEW_DIR
```

produit au même endroit :

- `teacher-draft.json` : brouillon **privé** au format d'import existant
  `ekole.education-teacher-draft/1`, plan propriétaire intact.
- `liaison.json` : empreinte SHA-256 du brouillon, mission/version/cours,
  statut des cartes, aucun droit d'exécution ni publication.
- `cartes/` : paquet transactionnel privé du propriétaire (seulement si le
  contrôle de projection de Kontexte l'autorise). Kamel ajoute un HTML
  imprimable lorsque son dépôt est résolu; l'absence de ce dépôt n'invalide
  pas le brouillon. L'option `--participants` est facultative, limitée à des
  profils **pseudonymes fictifs ou autorisés**, jamais des noms/courriels.

Ne pas modifier le brouillon sur disque après préparation : son empreinte
est vérifiée lors du retour. Orgo conserve son éditeur de ressources et la
sélection humaine de propositions, distincts du brouillon original.

## 2. Utiliser Orgo

Sur le **portail Orgo authentifié, installé et configuré par son propriétaire** :

1. Ouvrir `/education-session`, après connexion enseignant.
2. Importer `teacher-draft.json` depuis le dossier privé; vérifier les
   consignes/indices privés, les relations pédagogiques et les ressources.
3. Sélectionner les vrais identifiants du World et de sa Release, puis les
   UUID des comptes du roster autorisé. **Ne saisir aucune identité réelle
   lors de la qualification synthétique.** Orgo exige les droits de classe
   et le contrôle du roster; le script ne fournit ni compte ni jeton.
4. Confirmer la revue et créer la préparation. Utiliser séparément l'action
   d'admission d'Orgo, toujours sous ses propres contrôles.
5. Les étapes et validations d'Orgo sont par **rôle/équipe**. Respecter la
   médiation, les jointures, les affectations et la confidentialité.
6. Sur la séance, « Exporter les observations validées »; télécharger
   **tous** les lots d'une même révision si l'interface segmente le fichier.

Le snapshot étudié contient un runtime `local-qualification`. Cela ne
certifie pas un service scolaire déployé ni l'authentification SSO réelle.
Un fichier importable, une empreinte locale ou un UUID n'est jamais un titre
d'autorisation. Pas de lien public automatique, pas de transmission secrète
à Konnaxion, pas d'action API distante par le pack.

## 3. Retour de l'export Orgo

```text
python tools/tandem_handoff_v2.py evidence --handoff PRIVATE_HANDOFF --input ORGO_EXPORT.json --inkuisite PATH --out PRIVATE_NEW_DIR
```

Répéter `--input` pour chaque lot (ordre indifférent). Le script :

- refuse une révision mélangée, une mission/version/cours divergente, un
  lot manquant ou doublon, une étape hors plan, un autre rôle, une
  référence curriculaire non déclarée ou non proposée, ou une observation
  non acceptée;
- appelle l'adaptateur Inkuisite propriétaire sur les octets exacts du
  fichier;
- produit `inkuisite-01.json`, etc., comme observations **à revoir dans une
  grille**, sans note ni score; les accepter dans Inkuisite reste un acte
  humain;
- produit une synthèse privée et `attributions-a-revoir.json`, gabarit
  initialement vide et non confirmé.

L'export Orgo n'étant pas signé dans ce contrat, ce contrôle **ne prouve pas
l'identité de son auteur**. L'enseignant doit s'assurer qu'il provient du
portail Orgo authentifié et de la bonne séance. Le hash local garantit la
cohérence des fichiers et des reprises, pas leur authenticité distante.
Aucun groupe n'est traité comme un élève.

## 4. Contribution individuelle distincte et explicite

Compléter une **copie** de `attributions-a-revoir.json`, uniquement après
avoir confronté les observations de l'équipe aux contributions constatées
de chaque élève. Ne mettre que des pseudonymes opaques générés dans
l'établissement, pas de noms, courriels, identifiants de connexion, UUID
de compte ou données sensibles.

Conserver tous les champs de provenance du gabarit. Mettre
`export_verified_by_teacher` et `individual_review_confirmed` à `true`
seulement après ces deux contrôles; donner le pseudonyme local de
l'enseignant (forme `prof-<code>`). Renseigner seulement les attributions
réellement constatées, chacune **étape + élève**; par exemple les champs
suivants à adapter à la vraie référence d'étape du rapport :

```json
{
  "step_id": "invitation",
  "eleve_ref": "eleve-x73k",
  "individual_confirmed": true,
  "assistance": "avec_aide",
  "individual_observation": "L'élève a identifié les informations requises.",
  "decision": "a_reprendre",
  "objectif_ref": "qc-pri-fr-021",
  "review_note": "Revoir la clarté de la formulation individuellement."
}
```

Assistance : `autonome`, `avec_aide`, `non_determinee`. Décision
individuelle : `validee`, `a_reprendre`, `non_probante`; aucun défaut
automatique (choix obligatoire). Objectif : une des références
curriculaires présentes dans cette **étape revue** ou `null`. Ne pas
transformer un retour d'équipe en maîtrise individuelle; en cas de doute,
ne pas créer d'attribution et demander une observation individuelle.
Le registre local exige une observation et une note de revue distinctes
(800 caractères chacune max). L'historique de réaffectation et la
participation ne figurent pas dans l'export Orgo : **l'enseignant** vérifie
leur réalité, sans inférence logicielle.

```text
python tools/tandem_handoff_v2.py individual-import --handoff PRIVATE_HANDOFF --input ORGO_EXPORT.json --inkuisite PATH --review EDITED_PRIVATE_REVIEW.json --db PRIVATE_LEDGER.sqlite3 --confirm-individual-review
```

Le registre existant reçoit session, attributions, preuves et revues en
une transaction. Deux petites tables de provenance dans **ce même
SQLite** lient le brouillon et la révision reçus à la séance; elles ne
définissent ni utilisateur ni droit. Un nouvel import identique ne crée
aucune nouvelle preuve/revue. Un conflit annule toute la transaction au
lieu de modifier les preuves antérieures. Si une observation individuelle
doit être corrigée après import, faire une nouvelle revue autorisée
suivant le workflow du registre, ne pas réécrire la preuve d'origine.
L'outil ne fusionne pas un journal de séance local antérieur non lié à ce
workflow.

Consulter ensuite, depuis la racine du moteur :

```text
python -m tandem.portfolio_ledger --db PRIVATE_LEDGER.sqlite3 rapport SESSION_UUID eleve-x73k
python -m tandem.portfolio_ledger --db PRIVATE_LEDGER.sqlite3 portfolio SESSION_UUID eleve-x73k
```

Le second résultat contient **des candidats de portfolio privés**,
seulement pour des preuves explicitement validées; ni portfolio Konnaxion
écrit, ni publication, ni maîtrise automatique.

## 5. Contrôle local et limite de qualification

Les nouveaux tests couvrent les 17 préparations propriétaires, le verrou
des cartes, le chemin réel de sérialisation d'export par le module
TypeScript navigateur Orgo (Node moderne) pour une observation synthétique,
l'adaptateur Inkuisite réel, la validation des lots, les refus de sources,
la transaction du registre et l'idempotence. Les exports de séances de
classe y sont fictifs; le serveur, le fournisseur d'identité, PostgreSQL,
l'admission et l'exécution Work doivent être qualifiés sur l'installation
Orgo du propriétaire par les tests opérationnels Phase 5 existants.
