import json
from pathlib import Path
import sys
import types

from gamewright import dress
from gamewright.__main__ import main

ROOT = Path(__file__).resolve().parents[1]


def test_crate_workflow(tmp_path, monkeypatch):
    assert main([str(ROOT/'docs/GDD_TEMPLATE.md'), '--out', str(tmp_path)]) in (None, 0)
    spec = tmp_path/'props/supply_crate.spec.json'
    brief = tmp_path/'crate.reference.json'
    (tmp_path/'crate.png').write_bytes(b'\x89PNG\r\n\x1a\nfixture')
    brief.write_text(json.dumps({'schema':'levelforge.reference_brief/1','asset_id':'supply_crate',
        'size_wdh_m':json.loads(spec.read_text())['size_m'], 'role':'prop:supply_crate',
        'views':{'front':{'file':'crate.png'}}}))
    args = ['levelforge','generate',str(brief),'--spec',str(spec)]
    assert main(args) == 0
    calls = []
    def submit(endpoint, arguments):
        calls.append((endpoint, arguments))
        return types.SimpleNamespace(request_id='test-id')
    monkeypatch.setitem(sys.modules,'fal_client',types.SimpleNamespace(upload_file=lambda p:'mock://view',
        submit=submit,result=lambda endpoint, request_id:{'mesh':'mock://mesh'}))
    for _ in range(2):
        assert main(args+['--submit']) == 0
    assert len(calls)==1 and calls[0][1]['image_urls']==['mock://view']
    catalog = tmp_path/'catalog'
    for _ in range(2):
        assert main(['levelforge','register',str(brief),'--catalog',str(catalog),
            '--unity','Assets/Kit/Crate.prefab','--unreal','/Game/Kit/Crate']) == 0
    assert len(dress.load_catalog(str(catalog))['assets'])==1
    plan = tmp_path/'research_station.plan.json'
    record = json.loads(plan.read_text())
    record['approved'] = True
    plan.write_text(json.dumps(record))
    assert main(['dress',str(tmp_path),'--catalog',str(catalog)]) in (0,None)
    output=json.loads((tmp_path/'research_station.dress.json').read_text())
    crates=[i for i in output['instances'] if i['asset']['id']=='supply_crate']
    assert crates and all(i['asset']['unreal']=='/Game/Kit/Crate' and
                          i['asset']['unity']=='Assets/Kit/Crate.prefab' for i in crates)


def test_canvas_packaged_identically():
    assert (ROOT/'unity/com.enki.gamewright/Documentation~/LevelForge.html').read_bytes() == (
        ROOT/'unreal/GameWright/Resources/LevelForge/LevelForge.html').read_bytes()
