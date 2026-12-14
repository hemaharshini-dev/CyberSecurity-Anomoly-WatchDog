import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { Avatar, Box, IconButton, List, ListItemButton, Stack, Typography } from '@mui/material';
import { alpha } from '@mui/material/styles';
import GridViewRounded from '@mui/icons-material/GridViewRounded';
import RadarRounded from '@mui/icons-material/RadarRounded';
import QueryStatsRounded from '@mui/icons-material/QueryStatsRounded';
import ArticleOutlined from '@mui/icons-material/ArticleOutlined';
import TuneRounded from '@mui/icons-material/TuneRounded';
import NotificationsOutlined from '@mui/icons-material/NotificationsOutlined';
import ShieldOutlined from '@mui/icons-material/ShieldOutlined';
import LogoutRounded from '@mui/icons-material/LogoutRounded';
import { useAccount } from '../session';

export default function Sidebar({ close }) {
  const { role, username, logout } = useAccount();
  const { pathname } = useLocation();
  const groups = [
    ['Workspace', [['/', 'Dashboard', GridViewRounded], ['/incidents', 'Incidents', RadarRounded],
      ['/visualizations', 'Visualizations', QueryStatsRounded],
      ...(role === 'viewer' ? [] : [['/logs', 'Log viewer', ArticleOutlined]])]],
    ...(role === 'admin' ? [['Administration', [['/rules', 'Rule management', TuneRounded],
      ['/notifications', 'Notifications', NotificationsOutlined]]]] : [])
  ];
  return <Stack sx={{ height: '100%', p: 1.75 }}>
    <Stack direction="row" alignItems="center" spacing={1} sx={{ px: 1, py: 1.5, mb: 1.5 }}>
      <ShieldOutlined color="primary" sx={{ fontSize: 32 }} />
      <Typography sx={{ fontWeight: 750, fontSize: 21, letterSpacing: '-.8px' }}>Sentinel<Box component="span" color="primary.main">Ops</Box></Typography>
    </Stack>
    <Box component="nav" sx={{ flexGrow: 1 }}>
      {groups.map(([title, links]) => <List key={title} sx={{ mb: 1 }}>
        <Typography variant="overline" color="text.secondary" sx={{ ml: 1.5 }}>{title}</Typography>
        {links.map(([path, label, Icon]) => <ListItemButton key={path} component={Link} to={path}
          selected={pathname === path} aria-current={pathname === path ? 'page' : undefined} onClick={close}
          sx={{ my: .5, gap: 1.5, px: 1.5, py: 1.35, borderRadius: '9px', color: 'text.secondary',
            fontSize: 14, fontWeight: 550, '&.Mui-selected': { color: 'primary.main',
              bgcolor: t => alpha(t.palette.primary.main, .11) } }}>
          <Icon fontSize="small" />{label}
        </ListItemButton>)}
      </List>)}
    </Box>
    <Stack direction="row" spacing={1} alignItems="center" sx={{ borderTop: 1, borderColor: 'divider', pt: 2 }}>
      <Avatar sx={{ bgcolor: 'primary.main', color: 'primary.contrastText', width: 34, height: 34, fontSize: 16 }}>{username?.[0]?.toUpperCase()}</Avatar>
      <Box sx={{ flex: 1, minWidth: 0 }}>
        <Typography variant="body2" fontWeight={650} noWrap>{username}</Typography>
        <Typography variant="caption" color="text.secondary" textTransform="capitalize">{role}</Typography>
      </Box>
      <IconButton aria-label="Sign out" title="Sign out" onClick={logout}><LogoutRounded fontSize="small" /></IconButton>
    </Stack>
  </Stack>;
}
