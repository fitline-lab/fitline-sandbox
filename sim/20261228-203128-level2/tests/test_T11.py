import unittest
from shelf import models, server, cli
from io import StringIO

class TestISBN(unittest.TestCase):
    def setUp(self):
        models.reset()

    def test_isbn_api(self):
        status, book = server.dispatch('POST', '/books', {'title':'Dune','author':'Herbert','isbn':'0-123 456789'})
        self.assertEqual(status, 201)
        self.assertEqual(book['isbn'], '0123456789')
        self.assertEqual(server.dispatch('GET', '/isbn?isbn=0123456789'), (200, book))

    def test_invalid_and_taken(self):
        self.assertEqual(server.dispatch('POST','/books', {'title':'a','author':'b','isbn':'123'})[1], {'error':'that is not an isbn'})
        server.dispatch('POST','/books', {'title':'a','author':'b','isbn':'1234567890'})
        self.assertEqual(server.dispatch('POST','/books', {'title':'c','author':'d','isbn':'1234567890'})[1], {'error':'the isbn is taken'})

    def test_cli(self):
        out = StringIO()
        self.assertEqual(cli.main(['add-book','Dune','Herbert','--isbn','1234567890'], out), 0)
        cli.main(['isbn','1234-567890'], out)
        self.assertIn('Dune, by Herbert', out.getvalue())
