"""itr-autopilot — pre-fill an Indian ITR-3 draft on the income-tax e-filing
portal by replaying its own save API from a simple YAML input.

Modules:
  inputs        load + validate the YAML, resolve derived figures
  build_payload overlay figures onto your captured base draft -> save/wzrd body
  complete      schema + business-rule fixes
  validate      POST to returns/validate/wzrd (the portal's own validator)
  save_draft    POST to returns/save/wzrd  (saves the draft on your account)
  view_draft    GET  returns/view/wzrd     (read back what the portal stored)
  cli           one command: build -> validate -> (optionally) save
"""
__version__ = "0.1.0"
