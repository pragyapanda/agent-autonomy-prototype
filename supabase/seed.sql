-- Sample landlord, home and tenant with the fixed ids the agent uses (agent/store.py).
-- Invented people. Link the landlord to a real auth user by setting auth_user_id after you sign up.

insert into landlords (id, name, email)
values ('00000000-0000-4000-8000-000000000001', 'Marit Hovenkamp', 'marit.hovenkamp@example.com');

insert into properties (id, landlord_id, address)
values ('00000000-0000-4000-8000-000000000101', '00000000-0000-4000-8000-000000000001', 'Vinkenpad 5, Utrecht');

insert into tenants (id, landlord_id, property_id, name, email, phone)
values ('00000000-0000-4000-8000-000000000201', '00000000-0000-4000-8000-000000000001',
        '00000000-0000-4000-8000-000000000101', 'Ilse Brandsma', 'ilse.brandsma@example.com', '+31 6 1234 5678');
