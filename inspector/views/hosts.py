"""主机管理：列表、搜索、新增、编辑、删除。"""
import ipaddress

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import or_

from models import Host, db

hosts_bp = Blueprint("hosts", __name__, url_prefix="/hosts")


@hosts_bp.route("")
@login_required
def index():
    q = (request.args.get("q") or "").strip()
    env = (request.args.get("env") or "").strip()

    query = Host.query
    if q:
        like = f"%{q}%"
        query = query.filter(or_(Host.name.like(like), Host.ip.like(like)))
    if env:
        query = query.filter(Host.env == env)

    hosts = query.order_by(Host.id.asc()).all()
    return render_template("hosts/list.html", hosts=hosts, q=q, env=env)


def _fill_host(host: Host, form) -> list[str]:
    """把表单写进 host 对象，返回错误列表；有错误时不修改对象。"""
    name = (form.get("name") or "").strip()
    ip = (form.get("ip") or "").strip()
    errors: list[str] = []

    if not name:
        errors.append("名称不能为空")
    if not ip:
        errors.append("IP 不能为空")
    else:
        try:
            ipaddress.ip_address(ip)
        except ValueError:
            errors.append("IP 地址格式不正确")

    try:
        port = int(form.get("ssh_port") or 22)
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        port = 22
        errors.append("SSH 端口需为 1~65535 的数字")

    if not errors:
        dup = Host.query.filter(Host.ip == ip, Host.id != (host.id or 0)).first()
        if dup:
            errors.append(f"IP {ip} 已存在（主机 {dup.name}）")

    if errors:
        return errors

    host.name = name
    host.ip = ip
    host.ssh_port = port
    host.env = form.get("env") or "prod"
    host.ssh_user = (form.get("ssh_user") or "ops").strip()
    host.owner = (form.get("owner") or "").strip()
    host.remark = (form.get("remark") or "").strip()
    return []


@hosts_bp.route("/new", methods=["GET", "POST"])
@login_required
def create():
    host = Host(env="prod", ssh_port=22, ssh_user="ops")
    if request.method == "POST":
        errors = _fill_host(host, request.form)
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            db.session.add(host)
            db.session.commit()
            flash(f"主机 {host.name} 已添加", "success")
            return redirect(url_for("hosts.index"))
    return render_template("hosts/form.html", host=host, is_edit=False)


@hosts_bp.route("/<int:host_id>/edit", methods=["GET", "POST"])
@login_required
def edit(host_id: int):
    host = db.get_or_404(Host, host_id)
    if request.method == "POST":
        errors = _fill_host(host, request.form)
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            db.session.commit()
            flash("已保存", "success")
            return redirect(url_for("hosts.index"))
    return render_template("hosts/form.html", host=host, is_edit=True)


@hosts_bp.route("/<int:host_id>/delete", methods=["POST"])
@login_required
def delete(host_id: int):
    host = db.get_or_404(Host, host_id)
    db.session.delete(host)
    db.session.commit()
    flash(f"主机 {host.name} 已删除", "info")
    return redirect(url_for("hosts.index"))
