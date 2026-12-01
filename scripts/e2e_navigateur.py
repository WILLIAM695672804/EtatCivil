"""Test de bout en bout dans Chrome (Playwright).

Prérequis : pip install playwright && playwright install chromium ;
serveur lancé avec des données de démonstration neuves (python manage.py peupler).
Lancer : python scripts/e2e_navigateur.py
"""
import asyncio, datetime
from playwright.async_api import async_playwright, expect
B="http://127.0.0.1:8000"; errs=[]
async def ctx(b,w=390,h=844):
    c=await b.new_context(viewport={"width":w,"height":h}, locale="fr-FR"); p=await c.new_page()
    p.on("pageerror", lambda e: errs.append(str(e))); p.on("console", lambda m: errs.append(m.text) if m.type=="error" and "favicon" not in m.text and "404" not in m.text else None)
    return c,p
async def login(p,i,m="Demo#2026"):
    await p.goto(B+"/connexion/"); await p.fill("#identifiant",i); await p.fill("#mot_de_passe",m); await p.click("button[type=submit]"); await p.wait_for_url(lambda u: "/connexion/" not in u)
async def suiv(p): await p.click("[data-suiv]:visible")
async def main():
  async with async_playwright() as pw:
    b=await pw.chromium.launch()
    # 1. Inscription
    c,p=await ctx(b); await p.goto(B+"/inscription/")
    await suiv(p); await p.wait_for_timeout(200); await p.screenshot(path="captures/e2e_01_erreurs_champs.png")
    assert await p.locator(".erreur-champ").count()>=3, "erreurs sous champs"
    await p.fill("#nom","Fotso"); await p.fill("#prenoms","Alice"); await p.check("input[name=sexe][value=F]"); import random; await p.fill("#numero_cni",str(random.randint(300000000,399999999))); await suiv(p)
    await p.fill("#date_naissance","1995-04-02"); await p.fill("#lieu_naissance","Bafoussam"); await suiv(p)
    await p.fill("#telephone","699 11 22 33"); await suiv(p)
    await p.wait_for_selector("#recap .recap-bloc"); await p.screenshot(path="captures/e2e_02_recap.png")
    await p.click("[data-envoi]"); await p.wait_for_selector("dialog.modale"); await p.screenshot(path="captures/e2e_03_modale_mdp.png")
    codes=await p.locator("dialog .secret code").all_inner_texts(); ident,mdp=codes[0],codes[1]
    await p.click("dialog .boutons .btn"); await p.wait_for_url("**/connexion/")
    await login(p,ident,mdp); assert "/accueil/" in p.url; print("inscription+connexion OK", ident)
    # 2. Demande de naissance (Alice, mère)
    await p.goto(B+"/demandes/naissance/")
    await p.fill("#e-nom","Fotso"); await p.fill("#e-prenoms","Noé"); await p.select_option("#e-sexe","M")
    await p.fill("#e-dn",(datetime.date.today()-datetime.timedelta(days=5)).isoformat()); await p.fill("#e-ln","Douala"); await suiv(p)
    await p.check("input[name=_pere_mode][value=aucun]"); await suiv(p)
    assert await p.input_value("#mere-nom")=="FOTSO", "mère préremplie"
    await suiv(p); await suiv(p); await p.wait_for_selector("#recap .recap-bloc")
    await p.screenshot(path="captures/e2e_04_recap_naissance.png", full_page=True)
    await p.click("[data-envoi]"); await p.wait_for_url("**/demandes/NAI-*/"); await p.wait_for_selector(".toast")
    ref=p.url.rstrip("/").split("/")[-1]; await p.screenshot(path="captures/e2e_05_detail_toast.png"); print("demande naissance OK", ref)
    # 3. RDV
    await p.goto(B+f"/rendez-vous/?demande={ref}"); await p.wait_for_selector("#dates label")
    await p.check("input[name=_date] >> nth=0"); await suiv(p); await p.check("input[name=creneau] >> nth=0"); await suiv(p)
    await p.click("[data-envoi]"); await p.wait_for_selector(".toast"); await p.wait_for_timeout(300)
    await p.screenshot(path="captures/e2e_06_rdv.png", full_page=True)
    assert await p.locator("#mes-rdv [data-annuler]").count()==1; print("rdv OK")
    # 4. Refus mariage (Alice veut épouser Jean en monogamie -> Jean déjà marié -> RG5)
    await p.goto(B+"/demandes/mariage/")
    await p.fill("#epoux-nom","KOM"); await p.fill("#epoux-prenoms","Jean Fondjo"); await p.fill("#epoux-cni","100200300")
    dn=(datetime.date.today()-datetime.timedelta(days=365*34+40)).isoformat()
    await p.fill("#epoux-dn",dn); await p.fill("#epoux-ln","Douala"); await suiv(p); await suiv(p)
    await p.check("input[name=regime][value=MONOGAMIE]"); await p.fill("#dcp",(datetime.date.today()+datetime.timedelta(days=30)).isoformat()); await suiv(p)
    await p.click("[data-envoi]"); await p.wait_for_selector("dialog.modale"); await p.screenshot(path="captures/e2e_07_refus_mariage.png")
    txt=await p.locator("dialog").inner_text(); assert "Mariage impossible" in txt and "monogamie" in txt, txt; print("refus RG5 OK")
    await p.keyboard.press("Escape"); await p.wait_for_timeout(500)
    await p.goto(B+"/notifications/"); await p.wait_for_selector("#liste li")
    assert "Mariage impossible" in await p.locator("#liste").inner_text(), "modale enregistrée dans le centre"; print("centre de notifs OK")
    await c.close()
    # 5. Agent : traitement + acte
    c,p=await ctx(b,1440,900); await login(p,"AGT-0001")
    await p.goto(B+f"/agent/demandes/?ref={ref}"); await p.wait_for_selector("#form-statut")
    for s in ["EN_VERIFICATION","VALIDEE"]:
        await p.select_option("#nouveau",s); await p.click("#form-statut button[type=submit]")
        if s=="VALIDEE": await p.wait_for_selector("dialog.modale"); await p.screenshot(path="captures/e2e_08_confirm.png"); await p.click("dialog .boutons .btn >> nth=0")
        await p.wait_for_timeout(800)
    await p.wait_for_selector("#btn-acte"); await p.click("#btn-acte"); await p.click("dialog .boutons .btn >> nth=0"); await p.wait_for_selector(".toast")
    await p.wait_for_timeout(600); await p.screenshot(path="captures/e2e_09_agent_acte.png"); print("agent acte OK")
    # 6. Justificatifs (BF8) : rejet motivé, nouveau dépôt par la citoyenne, validation (RG9 à RG11)
    await p.goto(B+"/agent/justificatifs/"); await p.wait_for_selector("#lignes tr[data-id]")
    await p.click("#lignes tr[data-id] >> nth=0"); await p.wait_for_selector("#form-rejet")
    await p.screenshot(path="captures/e2e_10_justificatif_agent.png")
    await p.fill("#motif","Le cachet du tribunal est illisible. Merci de scanner de nouveau le jugement.")
    await p.click("#form-rejet button[type=submit]"); await p.wait_for_selector("dialog.modale"); await p.click("dialog .boutons .btn >> nth=0")
    await p.wait_for_selector(".toast"); print("rejet justificatif OK")
    await c.close()
    c,p=await ctx(b); await login(p,"CIT-10002"); await p.goto(B+"/situation-matrimoniale/"); await p.wait_for_selector("text=Déposer un justificatif")
    await p.click("text=Déposer un justificatif"); await p.wait_for_selector("#mariages label")
    assert "illisible" in await p.locator("#mes-justificatifs").inner_text()
    await suiv(p); await p.check("input[name=type_justificatif][value=DIVORCE]")
    await p.fill("#date_evenement",(datetime.date.today()-datetime.timedelta(days=10)).isoformat()); await p.fill("#reference_document","TGI-2026-0318-bis"); await suiv(p)
    await p.set_input_files("#fichier", files=[{"name":"jugement.pdf","mimeType":"application/pdf","buffer":b"%PDF-1.4 jugement de divorce (test)"}])
    await suiv(p); await p.wait_for_selector("#recap .recap-bloc"); await p.screenshot(path="captures/e2e_11_justificatif_recap.png", full_page=True)
    await p.click("[data-envoi]"); await p.wait_for_selector(".toast"); await p.wait_for_timeout(500)
    await p.screenshot(path="captures/e2e_12_justificatif_depose.png", full_page=True); print("dépôt justificatif OK")
    # Fichier refusé : mauvais format
    await c.close()
    c,p=await ctx(b,1440,900); await login(p,"AGT-0001")
    await p.goto(B+"/agent/justificatifs/"); await p.wait_for_selector("#lignes tr[data-id]")
    await p.click("#lignes tr[data-id] >> nth=0"); await p.click("#valider"); await p.wait_for_selector("dialog.modale")
    await p.screenshot(path="captures/e2e_13_validation.png"); await p.click("dialog .boutons .btn >> nth=0"); await p.wait_for_selector(".toast"); print("validation justificatif OK")
    await c.close()
    c,p=await ctx(b); await login(p,"CIT-10002"); await p.goto(B+"/situation-matrimoniale/"); await p.wait_for_selector("#situation .badge")
    txt=await p.locator("#situation").inner_text(); assert "Dissous par divorce" in txt and "Divorcé" in txt, txt; print("situation mise à jour OK")
    await p.screenshot(path="captures/e2e_14_situation.png", full_page=True)
    await c.close()
    # 7. Citoyenne télécharge son acte (Alice)
    c,p=await ctx(b); await login(p,ident,mdp); await p.goto(B+"/actes/"); await p.wait_for_selector("#miens li")
    await p.screenshot(path="captures/e2e_16_actes.png", full_page=True)
    assert await p.locator("#enfants a.btn-icone").count()==1, await p.locator("main").inner_text()
    r=await p.request.get(B+(await p.locator("#enfants a.btn-icone").get_attribute("href"))); assert r.headers["content-type"]=="application/pdf"; print("pdf OK")
    await c.close()
    # 8. Admin crée un agent
    c,p=await ctx(b,1440,900); await login(p,"ADM-0001"); await p.goto(B+"/administration/agents/?creer=1")
    await p.fill("#a-nom","Ngo"); await p.fill("#a-prenoms","Esther"); await p.check("input[name=permissions][value=TRAITER_DEMANDES]")
    await p.click("#form-agent button[type=submit]"); await p.wait_for_selector("dialog.modale"); await p.screenshot(path="captures/e2e_17_agent_cree.png")
    await p.click("dialog .boutons .btn"); await p.goto(B+"/administration/journal/"); await p.wait_for_selector("#lignes tr")
    await p.click("#onglet-admin"); await p.wait_for_timeout(600)
    assert "Création d'un agent" in await p.locator("#lignes").inner_text()
    await p.screenshot(path="captures/e2e_15_journal_admin.png"); print("admin + journaux OK")
    await c.close(); await b.close()
  print("ERREURS JS:", errs)
import os; os.makedirs("captures", exist_ok=True)
asyncio.run(main())
