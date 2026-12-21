if __name__ == '__main__':
    from playwright.sync_api import sync_playwright
    from pathlib import Path
    import tempfile,os,json
    tmp=tempfile.TemporaryDirectory()
    os.environ['USERPROFILE']=os.environ['HOME']=tmp.name
    import astronaut_desk as d
    p=d.ROOT/'research_cache'
    p.mkdir(parents=True)
    for s in d.CODES:
     (p/(s[3:]+'.json')).write_text(json.dumps(dict(bars=[dict(session='2026-12-%02d'%i,open=98+i,high=103+i,low=95+i,close=100+i,raw_close=100+i,volume=5000) for i in range(1,22)])))
    (d.ROOT/'overnight').mkdir()
    (d.ROOT/'overnight'/'2026-12-21.json').write_text('{"US.SPY":{"answer":"fixture"}}')
    (Path.home()/'Astronaut-Verification.json').write_text(json.dumps(dict(phase="CLOSED",asof=d.datetime.now(d.timezone.utc).isoformat(),status="Historical review US.QQQ",symbols={})))
    url=d.serve()
    with sync_playwright() as p:
     b=p.chromium.launch(channel="msedge",headless=True)
     page=b.new_page()
     errors=[]
     page.on('pageerror',lambda e:errors.append(e))
     page.goto(url)
     page.wait_for_selector("h1",timeout=3000)
     for w in [1440,390]:
      page.set_viewport_size({'width':w,'height':890})
      for i in range(10):
       page.locator('nav button').nth(i).click()
       assert page.evaluate("document.body.scrollWidth<=innerWidth"),(i,w)
       if i==1:
        page.fill('#filter','AMD')
        page.locator('tr[data-s=AMD]').click()
        assert page.locator('#symbol').input_value()=='AMD'
       if i==6:
        for name,value in zip('cnpmt',['ABC','5','3.40','3.60','level']):page.fill('[name='+name+']',value)
        page.locator('form button').click()
        assert '100.00' in page.inner_text('main')
       if i==7:
        page.get_by_text('2026-12-21',exact=True).click()
        page.wait_for_selector('#archive article',timeout=2000)
     assert not errors,errors
     print("desktop and mobile OK")
