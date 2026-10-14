from django.test.runner import DiscoverRunner

class SalonProTestRunner(DiscoverRunner):
    def run_tests(self, test_labels=None, **kwargs):
        # Permet manage.py test depuis la racine, sans découvrir le squelette historique.
        return super().run_tests(test_labels or ['utilisateurs', 'salons', 'services', 'finances', 'commandes', 'abonnements'], **kwargs)
