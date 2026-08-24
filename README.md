# G Injector

Installe **n'importe quelle app iOS (`.ipa`) sur un iPhone branché en USB**, depuis
Windows, avec un simple compte Apple gratuit. Pas de Mac, pas de compte
développeur payant, pas de jailbreak.

Interface Tauri + WebView2, moteur en Rust ([`idevice`](https://crates.io/crates/idevice)
et [`isideload`](https://crates.io/crates/isideload)).

## Ce qu'il fait

1. Vérifie que les composants Apple (pilote USB / Apple Mobile Device Support)
   sont là, et propose de les installer sinon.
2. Détecte l'iPhone branché.
3. Vérifie le `.ipa` que tu as choisi.
4. Ouvre une session développeur avec ton Apple ID, enregistre l'iPhone et
   gère le certificat (y compris la limite de 2 certificats d'un compte gratuit).
5. Signe l'app et l'installe.

Le mot de passe Apple est enregistré dans le **Gestionnaire d'identification
Windows**, chiffré pour ta session — jamais dans un fichier du projet.

## Après l'installation

Sur l'iPhone : **Réglages > Général > VPN et gestion de l'appareil**, ouvre le
profil à ton nom, puis « Faire confiance ». Sur iOS 16 et plus, si l'app refuse
de s'ouvrir : **Réglages > Confidentialité et sécurité > Mode développeur**.

Avec un compte Apple gratuit, **une app signée expire au bout de 7 jours** et
doit être réinjectée.

## Compiler

```sh
cargo build --release
```

L'exécutable sort dans `target/release/g-injector.exe`. Il est autonome : le
runtime C est lié en statique (voir `.cargo/config.toml`), donc pas de
`VCRUNTIME140.dll` à installer sur le poste cible. WebView2 reste nécessaire —
il est présent d'origine sur Windows 11 et sur Windows 10 à jour.

Pour l'inspecteur WebView2 pendant le développement :

```sh
cargo run --features debug-ui
```

## Origine

G Injector dérive de **Kosp Injection**, qui faisait exactement la même chose
pour une seule app : il lisait une source AltStore publiée dans un gist et
téléchargeait l'IPA de la dernière version. Ici l'app à injecter est un fichier
que tu choisis sur ton disque.

Ce que ça change dans le code, si tu compares les deux :

| | Kosp Injection | G Injector |
|---|---|---|
| Source de l'IPA | gist AltStore + téléchargement HTTP | fichier local (sélecteur natif ou glisser-déposer) |
| Étapes du pipeline | 7 | 6 (« version » + « téléchargement » → « vérification ») |
| Réseau propre à l'app | `reqwest` (source + IPA) | aucun (seules les bibliothèques Apple parlent au réseau) |
| Après signature | l'IPA temporaire est supprimé | **le fichier de l'utilisateur n'est jamais touché** |

## Récupérer une version compilée

Le workflow `.github/workflows/build.yml` compile à chaque push sur `master` et
dépose `g-injector-win32.zip` en **artefact de run** (onglet Actions). Il ne
publie sur aucun launcher : celui du réseau G sert Kosp Injection, et y pousser
depuis ici demanderait une entrée à part, décidée exprès.
