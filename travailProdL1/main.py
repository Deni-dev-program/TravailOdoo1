from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
import xmlrpc.client
import os
from dotenv import load_dotenv
from typing import Optional

load_dotenv()

app = FastAPI(title="Odoo ERP Integration")

templates = Jinja2Templates(directory="templates")

ODOO_URL = os.getenv("ODOO_URL", "http://localhost:8069")
ODOO_DB = os.getenv("ODOO_DB", "odoo")
ODOO_USERNAME = os.getenv("ODOO_USERNAME", "admin")
ODOO_PASSWORD = os.getenv("ODOO_PASSWORD", "admin")


class OdooClient:
    
    def __init__(self, url: str, db: str, username: str, password: str):
        self.url = url
        self.db = db
        self.username = username
        self.password = password
        self.common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common')
        self.models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object')
        self.uid = None
        self._authenticate()
    
    def _authenticate(self):
        try:
            print(f"[API] Connexion à Odoo: {self.url}")
            self.uid = self.common.authenticate(self.db, self.username, self.password, {})
            if not self.uid:
                raise Exception("Échec de l'authentification Odoo")
            print(f"[API] Authentification réussie (UID: {self.uid})")
        except Exception as e:
            raise Exception(f"Erreur de connexion à Odoo: {str(e)}")
    
    def search_read(self, model: str, domain: list = [], fields: list = [], limit: int = 100):
        try:
            print(f"[API] Appel search_read: model={model}, domain={domain}, fields={fields}")
            ids = self.models.execute_kw(
                self.db, self.uid, self.password,
                model, 'search', [domain],
                {'limit': limit}
            )
            print(f"[API] Résultat search: {len(ids)} enregistrements trouvés")
            if not ids:
                return []
            result = self.models.execute_kw(
                self.db, self.uid, self.password,
                model, 'read', [ids],
                {'fields': fields}
            )
            print(f"[API] Résultat read: {len(result)} enregistrements lus")
            return result
        except Exception as e:
            raise Exception(f"Erreur lors de la recherche: {str(e)}")
    
    def create(self, model: str, vals: dict):
        try:
            print(f"[API] Appel create: model={model}, vals={vals}")
            result = self.models.execute_kw(
                self.db, self.uid, self.password,
                model, 'create', [vals]
            )
            print(f"[API] Création réussie: ID={result}")
            return result
        except Exception as e:
            raise Exception(f"Erreur lors de la création: {str(e)}")
    
    def read(self, model: str, ids: list, fields: list = []):
        try:
            print(f"[API] Appel read: model={model}, ids={ids}, fields={fields}")
            result = self.models.execute_kw(
                self.db, self.uid, self.password,
                model, 'read', [ids],
                {'fields': fields}
            )
            print(f"[API] Résultat read: {len(result)} enregistrement(s) lu(s)")
            return result
        except Exception as e:
            raise Exception(f"Erreur lors de la lecture: {str(e)}")


try:
    odoo_client = OdooClient(ODOO_URL, ODOO_DB, ODOO_USERNAME, ODOO_PASSWORD)
except Exception as e:
    print(f"Erreur d'initialisation Odoo: {e}")
    odoo_client = None


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/products")
async def get_products():
    if not odoo_client:
        raise HTTPException(status_code=503, detail="Connexion Odoo non disponible")
    
    try:
        print("[HTTP] GET /api/products - Appel API Odoo pour récupérer les produits")
        products = odoo_client.search_read(
            model='product.template',
            domain=[('sale_ok', '=', True)],
            fields=['id', 'name', 'list_price', 'default_code'],
            limit=50
        )
        
        formatted_products = []
        for product in products:
            formatted_products.append({
                'id': product.get('id'),
                'name': product.get('name', 'Sans nom'),
                'price': product.get('list_price', 0.0),
                'code': product.get('default_code', '')
            })
        
        return {"success": True, "products": formatted_products}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la récupération des produits: {str(e)}")


@app.post("/api/orders")
async def create_order(
    product_id: int = Form(...),
    quantity: float = Form(1.0),
    partner_id: Optional[int] = Form(None)
):
    if not odoo_client:
        raise HTTPException(status_code=503, detail="Connexion Odoo non disponible")
    
    try:
        print(f"[HTTP] POST /api/orders - Création commande: product_id={product_id}, quantity={quantity}")
        if not partner_id:
            partners = odoo_client.search_read(
                model='res.partner',
                domain=[('is_company', '=', False)],
                fields=['id'],
                limit=1
            )
            if partners:
                partner_id = partners[0]['id']
            else:
                partner_id = odoo_client.create('res.partner', {
                    'name': 'Client Web',
                    'is_company': False
                })
        
        products_template = odoo_client.read('product.template', [product_id], ['name', 'list_price'])
        if not products_template:
            raise HTTPException(status_code=404, detail="Produit non trouvé")
        
        product_template = products_template[0]
        
        product_variants = odoo_client.search_read(
            model='product.product',
            domain=[('product_tmpl_id', '=', product_id)],
            fields=['id'],
            limit=1
        )
        
        product_variant_id = product_variants[0]['id'] if product_variants else product_id
        
        order_vals = {
            'partner_id': partner_id,
            'order_line': [(0, 0, {
                'product_id': product_variant_id,
                'product_uom_qty': quantity,
                'price_unit': product_template.get('list_price', 0.0)
            })]
        }
        
        print(f"[HTTP] Appel API Odoo: create('sale.order', {order_vals})")
        order_id = odoo_client.create('sale.order', order_vals)
        print(f"[HTTP] Commande créée avec succès dans Odoo: ID={order_id}")
        
        return {
            "success": True,
            "order_id": order_id,
            "message": f"Commande créée avec succès (ID: {order_id})"
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la création de la commande: {str(e)}")


@app.get("/api/orders/{order_id}")
async def get_order(order_id: int):
    if not odoo_client:
        raise HTTPException(status_code=503, detail="Connexion Odoo non disponible")
    
    try:
        print(f"[HTTP] GET /api/orders/{order_id} - Appel API Odoo pour récupérer la commande")
        orders = odoo_client.read(
            'sale.order',
            [order_id],
            ['id', 'name', 'state', 'amount_total', 'partner_id', 'order_line']
        )
        
        if not orders:
            raise HTTPException(status_code=404, detail="Commande non trouvée")
        
        order = orders[0]
        
        state_translation = {
            'draft': 'Brouillon',
            'sale': 'Confirmé',
            'done': 'Fait',
            'cancel': 'Annulé'
        }
        
        return {
            "success": True,
            "order": {
                "id": order.get('id'),
                "name": order.get('name', f'Commande #{order_id}'),
                "state": state_translation.get(order.get('state', 'draft'), order.get('state', 'Inconnu')),
                "amount_total": order.get('amount_total', 0.0),
                "partner_id": order.get('partner_id', [None, ''])[1] if order.get('partner_id') else 'N/A'
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur lors de la récupération de la commande: {str(e)}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
