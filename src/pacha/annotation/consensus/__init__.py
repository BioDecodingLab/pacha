"""The consensus rule of Annotation and the subscriber's derivation of each field's state.

``rule`` holds the vote on a field's counted answers (D-691), and ``judgement`` turns the vote
into the field's state, with the cases of sensitive species, blanks, unknowns and the waiver of
an absent expert (D-273, D-277, D-741, D-748). ``demand`` holds what each case demands of the
vote. ``experts`` names the experts on hand when an
answer arrived, and ``field_states`` reads the answers from the module's file and writes the
state they give (D-235, D-694). ``audit`` checks the Final fields of an observation field with
the two models of ``audit_models``, MACE and hierarchical Dawid-Skene (D-739). mutmut scores this
package alone in Annotation, as the test strategy scores the consensus rule (D-1119).
"""
