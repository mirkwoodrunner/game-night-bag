from flask import Blueprint, current_app, redirect, render_template, send_from_directory, url_for

bp = Blueprint("views", __name__)


@bp.get("/")
def home():
    return redirect(url_for("views.bag"))


@bp.get("/bag")
def bag():
    return render_template("placeholder.html", title="Bag")


@bp.get("/games")
def games():
    return render_template("placeholder.html", title="Games")


@bp.get("/favicon.ico")
def favicon():
    return send_from_directory(current_app.static_folder, "icon-192.png", mimetype="image/png")


@bp.get("/manifest.webmanifest")
def manifest():
    data = {
        "name": "Game Night Bag",
        "short_name": "Bag",
        "start_url": "/bag",
        "display": "standalone",
        "background_color": "#1b1d23",
        "theme_color": "#1b1d23",
        "icons": [
            {"src": url_for("static", filename="icon-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": url_for("static", filename="icon-512.png"), "sizes": "512x512", "type": "image/png"},
        ],
    }
    return data, 200, {"Content-Type": "application/manifest+json"}
