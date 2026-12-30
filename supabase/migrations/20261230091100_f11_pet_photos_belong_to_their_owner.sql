-- F-11: any signed-in user could overwrite or delete any pet photo, anyone
-- could list the bucket, and it accepted files of any type and size.
--
-- Each customer now writes only inside a folder named after their own user id.
-- The bucket stays public, so a photo is still served to whoever has its link
-- (the salon needs that), but the bucket can no longer be listed.

update storage.buckets
set file_size_limit = 5 * 1024 * 1024,
    allowed_mime_types = array['image/jpeg', 'image/png', 'image/webp']
where id = 'pet-photos';

drop policy "Pet photos are publicly accessible" on storage.objects;
drop policy "Authenticated users can upload pet photos" on storage.objects;
drop policy "Authenticated users can update pet photos" on storage.objects;
drop policy "Authenticated users can delete pet photos" on storage.objects;

create policy "Customers can upload pet photos to their own folder"
  on storage.objects for insert
  to authenticated
  with check (
    bucket_id = 'pet-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

create policy "Customers can list their own pet photos"
  on storage.objects for select
  to authenticated
  using (
    bucket_id = 'pet-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

create policy "Customers can replace their own pet photos"
  on storage.objects for update
  to authenticated
  using (
    bucket_id = 'pet-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  )
  with check (
    bucket_id = 'pet-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

create policy "Customers can delete their own pet photos"
  on storage.objects for delete
  to authenticated
  using (
    bucket_id = 'pet-photos'
    and (storage.foldername(name))[1] = (select auth.uid())::text
  );

-- A booking may only point to a photo inside the customer's own folder.
-- Checked when the path is set or changed, so bookings made before this
-- migration keep working.
create function private.check_booking_photo()
returns trigger
language plpgsql
security invoker
set search_path = ''
as $$
begin
  if current_user in ('anon', 'authenticated')
     and new.photo_path is not null
     and (tg_op = 'INSERT' or new.photo_path is distinct from old.photo_path)
     and new.photo_path not like new.customer_id::text || '/%' then
    raise exception 'The photo must be in the folder of the customer';
  end if;
  return new;
end;
$$;

create trigger check_booking_photo
  before insert or update of photo_path on public.bookings
  for each row execute function private.check_booking_photo();
