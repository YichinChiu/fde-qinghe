"""Identity-aware entry to the shared member service. The customer service subclasses it to add row scope.

The product passes the signed-in identity as the first thing every member tool sees. This base class changes
nothing: each scoped_* method calls the W05 method unchanged, so an unconfigured product returns W05 results.
Row scope belongs inside these methods (the query layer), not in prompts or in after_result.
"""
from ..w05.service import Service

class ScopedService(Service):
    def call(self, name, args, identity):
        if name == 'member_cohort': return self.scoped_cohort(args, identity)
        if name == 'get_member': return self.scoped_detail(args, identity)
        if name == 'member_relations': return self.scoped_relations(args, identity)
        return self.scoped_knowledge(args, identity)

    def scoped_cohort(self, args, identity): return self.cohort(args)
    def scoped_detail(self, args, identity): return self.detail(args)
    def scoped_relations(self, args, identity): return self.relations(args)
    def scoped_knowledge(self, args, identity): return Service.call(self, 'retrieve_knowledge', args)

    def registered_stores(self, member_id):
        """Registration stores of one member as bound in W05 objects; [] when unknown, None when no such member."""
        member = self.members.get(member_id)
        return None if member is None else list(member['registered_stores'])
