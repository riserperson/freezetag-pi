import requests


class ApiError(Exception):
    pass


class Api:
    """Client for freezetag-flask's JSON API (everything under /api).

    Every call sends the shared key in the X-API-Key header.
    """

    def __init__(self, base_url, api_key, timeout=8):
        self.base = base_url.rstrip("/") + "/api"
        self.session = requests.Session()
        self.session.headers["X-API-Key"] = api_key or ""
        self.timeout = timeout

    def _post(self, path, data=None):
        return self._call("post", path, json=data or {})

    def _call(self, method, path, **kwargs):
        try:
            r = self.session.request(method, self.base + path, timeout=self.timeout, **kwargs)
        except requests.RequestException:
            raise ApiError("Can't reach the server. Check the Wi-Fi.")
        if r.status_code == 401:
            raise ApiError("The server refused the API key. Check FREEZETAG_API_KEY in ~/.config/freezetag.env.")
        if not r.ok:
            try:
                msg = r.json().get("message") or r.reason
            except ValueError:
                msg = r.reason
            raise ApiError(f"{msg} ({r.status_code})")
        return r.json()

    def tap(self, tag):
        return self._post("/taps", {"tag": tag})

    def check_in(self, tag, barcode=None, product_id=None):
        data = {"tag": tag}
        if barcode:
            data["barcode"] = barcode
        if product_id is not None:
            data["product_id"] = product_id
        return self._post("/items", data)

    def quick_picks(self, limit=6):
        """Recent homemade names, [{id, name}], for one-tap buttons."""
        return self._call("get", "/quick-picks", params={"limit": limit})

    def restore(self, item_id):
        return self._post(f"/items/{item_id}/restore")
