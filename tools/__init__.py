"""IKONYA capability implementations.

Tool modules are deliberately not imported eagerly because desktop integrations
have optional native dependencies. The central capability registry discovers
only functions available in the current runtime.
"""
