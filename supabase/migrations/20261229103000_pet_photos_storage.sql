-- Pet photos: customers attach a photo of the pet to a booking.

insert into storage.buckets (id, name, public)
values ('pet-photos', 'pet-photos', true)
on conflict (id) do nothing;

create policy "Pet photos are publicly accessible"
  on storage.objects for select
  using (bucket_id = 'pet-photos');

create policy "Authenticated users can upload pet photos"
  on storage.objects for insert
  with check (bucket_id = 'pet-photos' and auth.role() = 'authenticated');

create policy "Authenticated users can update pet photos"
  on storage.objects for update
  using (bucket_id = 'pet-photos' and auth.role() = 'authenticated');

create policy "Authenticated users can delete pet photos"
  on storage.objects for delete
  using (bucket_id = 'pet-photos' and auth.role() = 'authenticated');
