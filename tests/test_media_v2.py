"""Qualification synthétique du flux médias privé (pas de publication propriétaire)."""
import csv
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import zlib
import struct

ENGINE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ENGINE))
sys.path.insert(0,str(ENGINE/'tools'))
import media_v2 as m


def png(color=17,size=120):
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes((color,40,60))*size)*size))+chunk(b'IEND',b'')


def write(path,content):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(content)
    return path


def js(path,obj):
    return write(path,json.dumps(obj).encode('utf-8'))


class PrivateMediaTest(unittest.TestCase):
    def setUp(self):
        temp=Path(tempfile.gettempdir()).resolve()
        # Some restricted runtimes fall back to the current repository as TMP.
        # The stage is intentionally forbidden there: keep the fixture external.
        self.tmp=tempfile.TemporaryDirectory(dir=ENGINE.parent if temp.is_relative_to(ENGINE) else temp)
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name)
        self.pack=self.base/'Ekole-Quebec'
        self.bank=self.base/'Iconik'
        self.state=self.bank/'compat/ekole/donnees/ecole-quebec'
        self.cid='qc-pri-ad-001'
        js(self.pack/'pack.json',{'format':'ekole.content-pack/0.1','id':'primaire-qc','cours':[{'id':self.cid}]})
        js(self.pack/'kristals'/self.cid/'experience/RESSOURCES_VISUELLES.json',{'visuels':[
            {'slot':'concept','placement':'decouvrir','texte_alternatif':'Image <privée>'},
            {'slot':'situation','placement':'explorer','texte_alternatif':'Exploration'}]})

    def plan(self,root=None,cid=None,disc='ad',theme='camping',slot='concept',alt='Scène'):
        state=root or self.state
        p=state/'lots'/theme/'PLAN-toutes.csv'
        p.parent.mkdir(parents=True,exist_ok=True)
        cid=cid or self.cid
        with p.open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.writer(f,delimiter=';')
            writer.writerow(['theme','discipline','cours_id','slot','sortie','alt_propose','prompt_final'])
            writer.writerow([theme,disc,cid,slot,f'lots/{theme}/{disc}/{cid}/{slot}.webp',alt,'Prompt owner'])

    def candidate_path(self,theme='camping',prefix='-lots',slot='concept',ext='png'):
        return self.state/prefix/theme/'ad'/self.cid/f'{slot}.{ext}'

    def inventory(self,theme=None):
        return m.inventory(self.pack,[self.bank],theme)

    def select(self,report,row=None,idx=0):
        row=row or next(r for r in report['rows'] if r['candidates'])
        c=row['candidates'][idx]
        selection=dict(report['selection_template'])
        selection['choices']=[{k:c[k] for k in ('course_id','slot','theme','candidate_id','sha256')}]
        return selection

    def test_plan_is_not_raster_and_markers_alone_are_not_proof(self):
        self.plan()
        write(self.state/'validations/camping/ad'/self.cid/'concept.sha256',b'0'*64)
        r=self.inventory('camping')
        self.assertEqual(r['physical_candidates'],0)
        self.assertEqual(r['rows'][0]['state'],'PLAN_OU_TRACE_SANS_RASTER')
        self.assertEqual(r['rows'][0]['marker_count'],1)
        self.assertFalse(r['publication_authorized'])

    @unittest.skipIf(m.Image is None,'Pillow absent')
    def test_real_rasters_ambiguity_and_exact_selection(self):
        self.plan()
        a=write(self.candidate_path(),png())
        b=write(self.candidate_path(prefix='collections/replicate-klein-4b/lots'),png(20))
        write(self.candidate_path(theme='jazz'),png(80))
        r=self.inventory('camping')
        row=r['rows'][0]
        self.assertEqual(row['state'],'AMBIGU_SELECTION_EXPLICITE')
        self.assertEqual(len(row['candidates']),2)
        chosen=self.select(r)
        o=self.base/'private-review'
        source={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (a,b)}
        manifest=m.stage(self.pack,[self.bank],chosen,o)
        self.assertFalse(manifest['publication_authorized'])
        item=manifest['items'][0]
        self.assertEqual(hashlib.sha256((o/item['staged_file']).read_bytes()).hexdigest(),item['sha256'])
        self.assertIn('Image &lt;privée&gt;',(o/'index.html').read_text())
        self.assertFalse(item['published'])
        self.assertTrue(all(hashlib.sha256(p.read_bytes()).hexdigest()==v for p,v in source.items()))
        self.assertFalse((self.pack/'publications').exists())
        with self.assertRaises(FileExistsError):
            m.stage(self.pack,[self.bank],chosen,o)

    @unittest.skipIf(m.Image is None,'Pillow absent')
    def test_stale_sha_refused_without_partial_directory(self):
        self.plan()
        path=write(self.candidate_path(),png())
        chosen=self.select(self.inventory('camping'))
        path.write_bytes(png(99))
        out=self.base/'stale'
        with self.assertRaisesRegex(ValueError,'absent ou modifié'):
            m.stage(self.pack,[self.bank],chosen,out)
        self.assertFalse(out.exists())

    @unittest.skipIf(m.Image is None,'Pillow absent')
    def test_stale_sidecar_or_format_mismatch_is_not_stageable(self):
        p=write(self.candidate_path(),png())
        write(self.state/'validations/camping/ad'/self.cid/'concept.sha256',b'1'*64)
        r=self.inventory('camping')
        self.assertEqual(r['rows'][0]['candidates'][0]['owner_image_validation'],'SHA256_DIVERGENT')
        with self.assertRaisesRegex(ValueError,'non qualifié'):
            m.stage(self.pack,[self.bank],self.select(r),self.base/'private')
        p.unlink()
        write(self.candidate_path(ext='webp'),png())
        r=self.inventory('camping')
        self.assertEqual(r['physical_candidates'],0)
        self.assertEqual(r['invalid_candidates'][0]['state'],'RASTER_INVALIDE')

    @unittest.skipIf(m.Image is None,'Pillow absent')
    def test_explicit_staged_canonical_upload_uses_existing_visual_gate(self):
        path=self.pack/'kristals'/self.cid/'experience/images/concept.png'
        write(path,png())
        report=self.inventory('canonique')
        out=self.base/'canon-private'
        staged=m.stage(self.pack,[self.bank],self.select(report),out)['items'][0]
        # Simulate a manual upload to a declared but now-empty fixture slot.
        path.unlink()
        raw=(out/staged['staged_file']).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),staged['sha256'])
        result=m.visuals.save_image(self.pack,self.cid,'concept',raw)
        self.assertFalse(result['published'])
        self.assertIsNone(m.visuals.published_file(self.pack,self.cid,'concept'))
        self.assertEqual(m.visuals.public_inventory(self.pack,self.cid)['visuels'],[])
        # Existing owner command requires explicit separate review; this is a fixture only.
        m.visuals.set_publication(self.pack,self.cid,'concept',True)
        self.assertEqual(m.visuals.public_inventory(self.pack,self.cid)['visuels'][0]['slot'],'concept')

    def test_no_decoder_blocks_staging(self):
        from unittest.mock import patch
        write(self.candidate_path(),png())
        with patch.object(m,'Image',None):
            r=self.inventory('camping')
            self.assertFalse(r['decoder_available'])
            self.assertFalse(r['rows'][0]['candidates'][0]['eligible_private_staging'])
            with self.assertRaisesRegex(ValueError,'Pillow'):
                m.stage(self.pack,[self.bank],self.select(r),self.base/'private')

    def test_wrong_discipline_and_undeclared_slot_not_invented(self):
        write(self.state/'lots/camping/ma'/self.cid/'concept.png',png())
        write(self.candidate_path(slot='mystery'),png())
        self.assertEqual(self.inventory('camping')['physical_candidates'],0)

    def test_symlink_and_output_public_guard(self):
        outside=write(self.base/'outside.png',png())
        path=self.candidate_path()
        path.parent.mkdir(parents=True)
        try:path.symlink_to(outside)
        except (OSError,NotImplementedError):self.skipTest('liens indisponibles')
        self.assertEqual(self.inventory('camping')['physical_candidates'],0)
        with self.assertRaises(ValueError):m.output_guard(self.pack/'private',[self.pack])
        with self.assertRaises(ValueError):m.output_guard(self.base/'site'/'stage',[self.pack])

    @unittest.skipIf(m.Image is None,'Pillow absent')
    def test_pastoral_plan_case_and_versioned_grade_not_published(self):
        self.pack=self.base/'Ekole-Pastorale'
        cid='EPC-FOI-001'
        js(self.pack/'pack.json',{'format':'ekole.content-pack/0.1','id':'ecole-pastorale','cours':[{'id':cid}]})
        self.state=self.bank/'compat/ekole/donnees/ecole-pastorale'
        self.plan(cid=cid.lower(),disc='foi',theme='vitrail')
        sha=hashlib.sha256(b'Prompt owner').hexdigest()
        p=write(self.state/'qualites/g1/versions'/sha[:16]/'lots/vitrail/foi'/cid.lower()/'concept.png',png())
        write(p.with_suffix('.prompt-sha256'),sha.encode('ascii'))
        inv=self.inventory('vitrail')
        row=inv['rows'][0]
        self.assertEqual(row['course_id'],cid)
        self.assertEqual(row['declaration'],'plan_proprietaire_seulement')
        self.assertEqual(row['candidates'][0]['prompt_version'],'CONCORDE_VERSION')
        out=self.base/'pastoral-private'
        m.stage(self.pack,[self.bank],self.select(inv),out)
        self.assertFalse((self.pack/'kristals').exists())


if __name__=='__main__':
    unittest.main()
