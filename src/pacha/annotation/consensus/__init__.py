"""The consensus rule of Annotation and the subscriber's derivation of each field's state.

``rule`` holds the vote as a pure function of a field's counted answers (D-691), and
``field_states`` reads those answers from the module's file and writes the state they give
(D-235, D-694). mutmut scores this package alone in Annotation, as the test strategy scores the
consensus rule (D-1119).
"""
