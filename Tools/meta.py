# -*- coding: utf-8 -*-
"""Tient les fichiers .meta d'Assets/ a jour.

Unity attache a chaque fichier et a chaque dossier d'Assets/ un fichier .meta qui
porte son identite (GUID). Le projet les versionne : sans eux, toute reference a un
asset se casse (voir CLAUDE.md). Quand un script est ecrit hors d'Unity -- ce que
fait Claude --, personne ne cree son .meta ; et quand un fichier est supprime, son
.meta reste orphelin.

    python3 Tools/meta.py          # cree les manquants, supprime les orphelins

Les GUID sont DETERMINISTES (derives du chemin) : relancer le script ne change rien,
et deux machines produisent le meme .meta.
"""
import hashlib, os, sys

ROOT = "Assets"

SCRIPT = """fileFormatVersion: 2
guid: {guid}
MonoImporter:
  externalObjects: {{}}
  serializedVersion: 2
  defaultReferences: []
  executionOrder: 0
  icon: {{instanceID: 0}}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""

FOLDER = """fileFormatVersion: 2
guid: {guid}
folderAsset: yes
DefaultImporter:
  externalObjects: {{}}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""

OTHER = """fileFormatVersion: 2
guid: {guid}
DefaultImporter:
  externalObjects: {{}}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""


# Une police (.ttf, .otf) : "Dynamic", Unity dessine les lettres a la demande,
# dans toutes les tailles, accents compris.
FONT = """fileFormatVersion: 2
guid: {guid}
TrueTypeFontImporter:
  externalObjects: {{}}
  serializedVersion: 4
  fontSize: 16
  forceTextureCase: -2
  characterSpacing: 0
  characterPadding: 1
  includeFontData: 1
  fontNames:
  - {family}
  fallbackFontReferences: []
  customCharacters: 
  fontRenderingMode: 1
  ascentCalculationMode: 1
  useLegacyBoundsCalculation: 0
  shouldRoundAdvanceValue: 1
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""

# Un shader (.shader) : le code qui dit a la carte graphique comment peindre.
SHADER = """fileFormatVersion: 2
guid: {guid}
ShaderImporter:
  externalObjects: {{}}
  defaultTextures: []
  nonModifiableTextures: []
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""

TEXT = """fileFormatVersion: 2
guid: {guid}
TextScriptImporter:
  externalObjects: {{}}
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""


AUDIO = """fileFormatVersion: 2
guid: {guid}
AudioImporter:
  externalObjects: {{}}
  serializedVersion: 8
  defaultSettings:
    serializedVersion: 2
    loadType: 0
    sampleRateSetting: 0
    sampleRateOverride: 44100
    compressionFormat: 1
    quality: 1
    conversionMode: 0
    preloadAudioData: 0
  platformSettingOverrides: {{}}
  forceToMono: 0
  normalize: 1
  loadInBackground: 0
  ambisonic: 0
  3D: 1
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""


# (02/10) Les MUSIQUES (Resources/Music) : lues en STREAMING (loadType 2) -- trois minutes
# decompressees en memoire, c'est 30 Mo par morceau ; en streaming, presque rien.
MUSIC = AUDIO.replace("    loadType: 0", "    loadType: 2").replace("  loadInBackground: 0", "  loadInBackground: 1").replace("  3D: 1", "  3D: 0")


# (08/12) Un MODELE 3D (.fbx, fait dans Blender par Tools/blender/kit.py) : l'importeur de
# modeles d'Unity, sans animation, a l'echelle du fichier (1 m Blender = 1 unite), tangentes
# calculees (la pierre a relief en a besoin). Unity complete les reglages absents.
MODEL = """fileFormatVersion: 2
guid: {guid}
ModelImporter:
  serializedVersion: 22200
  internalIDToNameTable: []
  externalObjects: {{}}
  materials:
    materialImportMode: 1
    materialName: 0
    materialSearch: 1
    materialLocation: 1
  animations:
    legacyGenerateAnimations: 4
    clipAnimations: []
    isReadable: 0
  meshes:
    lODScreenPercentages: []
    globalScale: 1
    meshCompression: 0
    addColliders: 0
    importVisibility: 1
    importBlendShapes: 0
    importCameras: 0
    importLights: 0
    generateSecondaryUV: 0
    useFileUnits: 1
    keepQuads: 0
    weldVertices: 1
    useFileScale: 1
  tangentSpace:
    normalSmoothAngle: 60
    normalImportMode: 0
    tangentImportMode: 3
    normalCalculationMode: 4
  importAnimation: 0
  animationType: 0
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""


def guid_for(path):
    return hashlib.md5(("fief:" + path.replace(os.sep, "/")).encode("utf-8")).hexdigest()


def main():
    created, removed = [], []

    # 1. les orphelins : un .meta dont le fichier ou le dossier n'existe plus
    for dp, dn, fn in os.walk(ROOT):
        for f in fn:
            if not f.endswith(".meta"):
                continue
            target = os.path.join(dp, f[:-5])
            if not os.path.exists(target):
                os.remove(os.path.join(dp, f))
                removed.append(target)

    # 2. les dossiers devenus vides (Unity les recreerait avec un .meta neuf)
    for dp, dn, fn in sorted(os.walk(ROOT), key=lambda t: -t[0].count(os.sep)):
        if dp != ROOT and not os.listdir(dp):
            os.rmdir(dp)
            meta = dp + ".meta"
            if os.path.exists(meta):
                os.remove(meta)
            removed.append(dp + "/")

    # 3. les manquants
    for dp, dn, fn in os.walk(ROOT):
        for name in dn + fn:
            if name.endswith(".meta"):
                continue
            path = os.path.join(dp, name)
            meta = path + ".meta"
            if os.path.exists(meta):
                continue
            if os.path.isdir(path):
                template = FOLDER
            elif name.endswith(".cs"):
                template = SCRIPT
            elif name.lower().endswith((".ttf", ".otf")):
                template = FONT
            elif name.lower().endswith(".shader"):
                template = SHADER
            elif name.lower().endswith(".fbx"):
                template = MODEL
            elif name.lower().endswith((".txt", ".json", ".md")):
                template = TEXT
            elif name.lower().endswith((".ogg", ".wav", ".mp3")) and "Resources/Music" in path.replace(os.sep, "/"):
                template = MUSIC
            elif name.lower().endswith((".ogg", ".wav", ".mp3")):
                # (02/10) Un son : l'importeur audio d'Unity (sinon, "DefaultImporter", Unity
                # n'en ferait pas un AudioClip et Resources.LoadAll ne le trouverait pas).
                template = AUDIO
            else:
                template = OTHER
            with open(meta, "w", newline="\n") as out:
                family = os.path.splitext(name)[0]
                out.write(template.format(guid=guid_for(path), family=family))
            created.append(path)

    for p in created:
        print("  cree      " + p + ".meta")
    for p in removed:
        print("  supprime  " + p)
    if not created and not removed:
        print("  .meta a jour")


if __name__ == "__main__":
    main()
