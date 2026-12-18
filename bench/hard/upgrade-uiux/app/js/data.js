const PRODUCTS = {
  'DRP-01': { name: 'Ceramic pour-over dripper', price: 3200, img: 'img/dripper.svg' },
  'KTL-02': { name: 'Gooseneck kettle 1.0 L', price: 8900, img: 'img/kettle.svg' },
  'FLT-03': { name: 'Paper filters, pack of 100', price: 900, img: 'img/filters.svg' },
  'GRN-04': { name: 'Hand burr grinder', price: 12500, img: 'img/grinder.svg' },
  'CRF-05': { name: 'Glass carafe 600 ml', price: 2850, img: 'img/carafe.svg' },
  'BNS-06': { name: 'Huila single-origin beans, 250 g', price: 1890, img: 'img/beans.svg' }
};

const SHIPPING = {
  standard: { label: 'Standard (3–5 business days)', price: 800 },
  express: { label: 'Express (1–2 business days)', price: 1900 }
};

const TAX_RATE = 0.0875;

const ORDERS = [
  { id: 1042, customer: 'Mina Park', email: 'mina.park@fastmail.com', phone: '+1 206 555 0182', address: ['1418 Pine St, Apt 5', 'Seattle, WA 98101', 'United States'], items: [['DRP-01', 1], ['FLT-03', 2]], ship: 'standard', status: 'pending', daysAgo: 0, time: '09:14', note: '' },
  { id: 1041, customer: 'Daniel Okafor', email: 'd.okafor@brightline.io', phone: '+1 312 555 0147', address: ['220 W Huron St, Suite 400', 'Chicago, IL 60654', 'United States'], items: [['GRN-04', 1], ['BNS-06', 2]], ship: 'express', status: 'paid', daysAgo: 0, time: '07:52', note: 'Office order, deliver to reception.' },
  { id: 1040, customer: 'Sofia Márquez', email: 'sofia.marquez@gmail.com', phone: '+1 512 555 0110', address: ['3907 Speedway', 'Austin, TX 78751', 'United States'], items: [['KTL-02', 1]], ship: 'standard', status: 'paid', daysAgo: 1, time: '18:31', note: '' },
  { id: 1039, customer: 'Liam Chen', email: 'liam.chen@outlook.com', phone: '+1 415 555 0199', address: ['88 Clementina St', 'San Francisco, CA 94105', 'United States'], items: [['BNS-06', 4]], ship: 'standard', status: 'pending', daysAgo: 2, time: '12:05', note: '' },
  { id: 1038, customer: 'Priya Raman', email: 'priya@ramanstudio.com', phone: '+1 646 555 0123', address: ['55 Bethune St, 3F', 'New York, NY 10014', 'United States'], items: [['DRP-01', 2], ['CRF-05', 2], ['FLT-03', 2]], ship: 'express', status: 'shipped', daysAgo: 3, time: '15:40', note: 'Gift — please leave the invoice out of the box.' },
  { id: 1037, customer: 'Noah Fischer', email: 'noah.fischer@posteo.de', phone: '+1 503 555 0168', address: ['1220 SE Belmont St', 'Portland, OR 97214', 'United States'], items: [['FLT-03', 5]], ship: 'standard', status: 'paid', daysAgo: 4, time: '10:22', note: '' },
  { id: 1036, customer: 'Hana Yoshida', email: 'hana.yoshida@icloud.com', phone: '+1 808 555 0134', address: ['1600 Kapiolani Blvd', 'Honolulu, HI 96814', 'United States'], items: [['KTL-02', 1], ['DRP-01', 1]], ship: 'express', status: 'shipped', daysAgo: 6, time: '08:03', note: '' },
  { id: 1035, customer: 'Ethan Brooks', email: 'ethan@brooksandco.com', phone: '+1 617 555 0175', address: ['14 Newbury St', 'Boston, MA 02116', 'United States'], items: [['GRN-04', 2]], ship: 'standard', status: 'shipped', daysAgo: 8, time: '16:47', note: '' },
  { id: 1034, customer: 'Amara Nwosu', email: 'amara.nwosu@proton.me', phone: '+1 404 555 0191', address: ['730 Peachtree St NE', 'Atlanta, GA 30308', 'United States'], items: [['BNS-06', 2], ['FLT-03', 1]], ship: 'standard', status: 'shipped', daysAgo: 9, time: '11:15', note: '' },
  { id: 1033, customer: 'Lucas Moreau', email: 'lucas.moreau@gmail.com', phone: '+1 305 555 0116', address: ['1201 Brickell Ave', 'Miami, FL 33131', 'United States'], items: [['CRF-05', 1]], ship: 'standard', status: 'cancelled', daysAgo: 11, time: '19:58', note: '' },
  { id: 1032, customer: 'Grace Kim', email: 'grace.kim@hey.com', phone: '+1 213 555 0152', address: ['600 S Spring St', 'Los Angeles, CA 90014', 'United States'], items: [['KTL-02', 1], ['BNS-06', 3]], ship: 'express', status: 'shipped', daysAgo: 13, time: '13:26', note: '' },
  { id: 1031, customer: 'Mateo Rossi', email: 'mateo.rossi@libero.it', phone: '+1 720 555 0108', address: ['1550 Wynkoop St', 'Denver, CO 80202', 'United States'], items: [['DRP-01', 1], ['FLT-03', 3]], ship: 'standard', status: 'shipped', daysAgo: 15, time: '09:41', note: '' },
  { id: 1030, customer: 'Olivia Grant', email: 'olivia.grant@yahoo.com', phone: '+1 615 555 0187', address: ['401 Church St', 'Nashville, TN 37219', 'United States'], items: [['GRN-04', 1]], ship: 'standard', status: 'shipped', daysAgo: 18, time: '14:12', note: '' },
  { id: 1029, customer: 'Bartholomew Alexander Fitzgerald-Montgomery III, Northwind Hospitality Group International', email: 'purchasing@northwind-hospitality.com', phone: '+1 702 555 0139', address: ['3355 Las Vegas Blvd S, Receiving Dock B', 'Las Vegas, NV 89109', 'United States'], items: [['KTL-02', 3], ['DRP-01', 6], ['FLT-03', 12], ['BNS-06', 10]], ship: 'express', status: 'paid', daysAgo: 21, time: '10:30', note: 'Deliver to receiving dock B, Mon–Fri 7am–3pm only.' },
  { id: 1028, customer: 'Yusuf Demir', email: 'yusuf.demir@gmail.com', phone: '+1 202 555 0164', address: ['1100 13th St NW', 'Washington, DC 20005', 'United States'], items: [['CRF-05', 1], ['FLT-03', 1]], ship: 'standard', status: 'shipped', daysAgo: 24, time: '17:09', note: '' },
  { id: 1027, customer: 'Chloe Martin', email: 'chloe.martin@orange.fr', phone: '+1 919 555 0127', address: ['410 Glenwood Ave', 'Raleigh, NC 27603', 'United States'], items: [['BNS-06', 1]], ship: 'standard', status: 'cancelled', daysAgo: 27, time: '08:55', note: '' },
  { id: 1026, customer: 'Arjun Mehta', email: 'arjun.mehta@gmail.com', phone: '+1 469 555 0193', address: ['2200 Ross Ave', 'Dallas, TX 75201', 'United States'], items: [['GRN-04', 1], ['DRP-01', 1], ['FLT-03', 2]], ship: 'express', status: 'shipped', daysAgo: 33, time: '12:38', note: '' },
  { id: 1025, customer: 'Ella Novak', email: 'ella.novak@seznam.cz', phone: '+1 612 555 0145', address: ['250 Marquette Ave', 'Minneapolis, MN 55401', 'United States'], items: [['KTL-02', 1]], ship: 'standard', status: 'shipped', daysAgo: 38, time: '15:03', note: '' },
  { id: 1024, customer: 'Samuel Adeyemi', email: 'sam.adeyemi@gmail.com', phone: '+1 267 555 0172', address: ['1500 Market St', 'Philadelphia, PA 19102', 'United States'], items: [['BNS-06', 6]], ship: 'standard', status: 'shipped', daysAgo: 44, time: '11:47', note: '' },
  { id: 1023, customer: 'Isla Thompson', email: 'isla.thompson@me.com', phone: '+1 801 555 0118', address: ['175 S Main St', 'Salt Lake City, UT 84111', 'United States'], items: [['CRF-05', 2], ['DRP-01', 1]], ship: 'standard', status: 'shipped', daysAgo: 52, time: '09:20', note: '' }
];
