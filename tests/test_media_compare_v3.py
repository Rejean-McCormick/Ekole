"""Targeted raster revalidation and private visual comparison (synthetic PNG)."""
import hashlib,json,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
from test_media_v2 import png,write,js

ENGINE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ENGINE/'tools'))
import media_compare_v3 as compare
import media_v2 as media

@unittest.skipIf(media.Image is None,'Pillow absent')
class CompareTest(unittest.TestCase):
    def setUp(self):
        temp=Path(tempfile.gettempdir()).resolve()
        self.tmp=tempfile.TemporaryDirectory(dir=ENGINE.parent if temp.is_relative_to(ENGINE) else temp)
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.pack=self.root/'pack';self.bank=self.root/'Iconik'
        self.state=self.bank/'compat/ekole/donnees/ecole-quebec'
        self.cid='qc-pri-ad-001'
        js(self.pack/'pack.json',{'format':'ekole.content-pack/0.1','id':'primaire-qc','cours':[{'id':self.cid}]})
        js(self.pack/'kristals'/self.cid/'experience/RESSOURCES_VISUELLES.json',{'visuels':[
            {'slot':'concept','placement':'decouvrir','texte_alternatif':'A <script> & B'},
            {'slot':'situation','placement':'explorer','texte_alternatif':'Situation'}]})
        self.a=write(self.state/'lots/camping/ad'/self.cid/'concept.png',png(2))
        self.b=write(self.state/'collections/test/lots/camping/ad'/self.cid/'concept.png',png(3))
        self.c=write(self.state/'-lots/camping/ad'/self.cid/'concept.png',png(2))
        self.other=write(self.state/'lots/jazz/ad'/self.cid/'situation.png',png(8))
        self.report=media.inventory(self.pack,[self.bank])

    def test_compare_two_hashes_dedup_and_explicit_empty_selection(self):
        out=self.root/'compare'
        m=compare.compare(self.pack,[self.bank],self.report,out)
        self.assertEqual(m['scenes'],1);self.assertEqual(m['physical_copies'],2)
        manifest=json.loads((out/'manifest.json').read_text())
        self.assertEqual(len(manifest['items']),2)
        self.assertFalse(manifest['publication_authorized'])
        for c in manifest['items']:
            self.assertEqual(hashlib.sha256((out/c['staged_file']).read_bytes()).hexdigest(),c['sha256'])
        html=(out/'index.html').read_text()
        self.assertIn('A &lt;script&gt; &amp; B',html)
        self.assertIn('"choices": []',html)
        self.assertIn('Aucune décision',html)
        self.assertFalse((self.pack/'publications').exists())
        with self.assertRaises(FileExistsError):compare.compare(self.pack,[self.bank],self.report,out)

    def test_stale_source_rejected(self):
        self.b.write_bytes(png(9))
        out=self.root/'compare'
        with self.assertRaisesRegex(ValueError,'Sources modifiées'):
            compare.compare(self.pack,[self.bank],self.report,out)
        self.assertFalse(out.exists())

    def test_stage_decodes_only_targeted_scene(self):
        r=next(r for r in self.report['rows'] if r['theme']=='camping' and r['slot']=='concept')
        c=r['candidates'][0]
        s=dict(self.report['selection_template'])
        s['choices']=[{k:c[k] for k in ('course_id','slot','theme','candidate_id','sha256')}]
        with patch.object(media,'inspect_raster',wraps=media.inspect_raster) as inspect:
            media.stage(self.pack,[self.bank],s,self.root/'stage')
            decoded={Path(call.args[0]).name for call in inspect.call_args_list}
        self.assertEqual(decoded,{'concept.png'})

    def test_compare_target_and_pagination(self):
        with patch.object(media,'inspect_raster',wraps=media.inspect_raster) as inspect:
            res=compare.compare(self.pack,[self.bank],self.report,self.root/'one',mode='eligible',limit=1)
            decoded={Path(call.args[0]).name for call in inspect.call_args_list}
        self.assertEqual(decoded,{'concept.png'})
        self.assertEqual(res['next_offset'],1)
        res=compare.compare(self.pack,[self.bank],self.report,self.root/'two',mode='eligible',limit=1,offset=1)
        self.assertEqual(res['physical_copies'],1)
        self.assertIsNone(res['next_offset'])

    def test_block_public_output_and_wrong_pack(self):
        with self.assertRaises(ValueError):compare.compare(self.pack,[self.bank],self.report,self.pack/'out')
        report=dict(self.report,pack_id='ecole-pastorale')
        with self.assertRaises(ValueError):compare.compare(self.pack,[self.bank],report,self.root/'other')
        self.assertFalse((self.root/'other').exists())

if __name__=='__main__':unittest.main()
