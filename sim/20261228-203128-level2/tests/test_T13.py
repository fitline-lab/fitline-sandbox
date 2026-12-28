import io
import unittest
from shelf import models, server
from shelf import cli

class TestDamage(unittest.TestCase):
    def setUp(self): models.reset()
    def test_damage_repair(self):
        _, b = server.dispatch('POST','/books',{'title':'Dune','author':'Herbert'})
        _, m = server.dispatch('POST','/members',{'name':'Ada'})
        server.dispatch('POST','/loans',{'book_id':b['id'],'member_id':m['id']})
        self.assertEqual(server.dispatch('POST','/returns',{'book_id':b['id'],'damage':' torn '} )[1]['book_id'], b['id'])
        self.assertEqual(server.dispatch('POST','/loans',{'book_id':b['id'],'member_id':m['id']}), (409, {'error':'the book is damaged'}))
        self.assertEqual(server.dispatch('POST','/books/repair',{'id':b['id']})[1]['damage'], None)
    def test_cli(self):
        b=models.add_book('Dune','Herbert'); b.damage='torn'
        out=io.StringIO(); cli.main(['damaged'],out)
        self.assertIn('(damaged)',out.getvalue())
