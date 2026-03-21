import type { NavItem } from './Sidebar.types';

export function getIcon(icon: NavItem['icon']): string {
  switch (icon) {
    case 'book':
      return '📚';
    case 'chat':
      return '💬';
    default:
      return '📄';
  }
}
