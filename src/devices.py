"""Discover personal, untagged Tailscale peers; actual eligibility is checked by Taildrop."""
from sendspan_i18n import tr
import ipaddress,json,subprocess

def parse_devices(status):
    owner=status.get('Self',{}).get('UserID')
    if not owner: raise ValueError(tr('Compte Tailscale non identifié.'))
    result=[]
    for p in (status.get('Peer') or {}).values():
        if p.get('UserID')!=owner or p.get('Tags') or p.get('Expired') or p.get('ShareeNode'): continue
        for ip in p.get('TailscaleIPs') or []:
            try:
                if ipaddress.ip_address(ip) not in ipaddress.ip_network('100.64.0.0/10'): continue
            except ValueError: continue
            result.append({'ip':ip,'name':p.get('HostName') or ip,'os':p.get('OS') or '?','online':p.get('Online') is True})
            break
    return sorted(result,key=lambda p:(not p['online'],p['name'].casefold(),p['ip']))

def running_devices(status):
    if status.get('BackendState') != 'Running':
        raise ValueError(tr('Tailscale n’est pas connecté.'))
    return parse_devices(status)

def discover():
    status=json.loads(subprocess.check_output(['/usr/bin/tailscale','status','--json'],timeout=8))
    return running_devices(status)

